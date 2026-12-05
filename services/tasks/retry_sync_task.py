import asyncio
import random
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum

import aiohttp
from discord.errors import HTTPException, RateLimited

from config import OkoBot
from logs.loggers import bot_logger
from models.sync_task_models import (
    EstadoTareaSyncDiscord,
    TareaSyncDiscord,
)


class DecisionErrorDiscord(StrEnum):
    REINTENTAR = "reintentar"
    BLOQUEAR = "bloquear"
    RECONCILIAR = "reconciliar"


@dataclass(frozen=True)
class EvaluacionErrorDiscord:
    decision: DecisionErrorDiscord
    retraso_segundos: float | None
    codigo_http: int | None
    motivo: str


def _retraso_exponencial(intento: int) -> float:
    intervalo_maximo = min(2 ** min(intento - 1, 12), 3600)
    return random.uniform(intervalo_maximo / 2, intervalo_maximo)


def _retry_after(error: HTTPException) -> float | None:
    headers = getattr(error.response, "headers", {})
    valor = headers.get("Retry-After")
    if valor is None:
        return None

    try:
        retraso = float(valor)
    except (TypeError, ValueError):
        return None

    return max(retraso, 0.0)


def evaluar_error_discord(
    error: Exception, intento: int
) -> EvaluacionErrorDiscord | None:
    """Clasifica errores conocidos; None indica que el error debe propagarse."""

    if intento < 1:
        raise ValueError("El número de intento debe ser mayor o igual a uno.")

    if isinstance(error, RateLimited):
        return EvaluacionErrorDiscord(
            decision=DecisionErrorDiscord.REINTENTAR,
            retraso_segundos=max(error.retry_after, 0.0),
            codigo_http=429,
            motivo=str(error),
        )

    if isinstance(error, HTTPException):
        if error.status == 404:
            return EvaluacionErrorDiscord(
                decision=DecisionErrorDiscord.RECONCILIAR,
                retraso_segundos=None,
                codigo_http=error.status,
                motivo=error.text or str(error),
            )

        if error.status == 429:
            retraso = _retry_after(error)
            if retraso is None:
                return EvaluacionErrorDiscord(
                    decision=DecisionErrorDiscord.BLOQUEAR,
                    retraso_segundos=None,
                    codigo_http=error.status,
                    motivo=error.text or str(error),
                )
            return EvaluacionErrorDiscord(
                decision=DecisionErrorDiscord.REINTENTAR,
                retraso_segundos=retraso,
                codigo_http=error.status,
                motivo=error.text or str(error),
            )

        if error.status in {408, 425} or 500 <= error.status < 600:
            return EvaluacionErrorDiscord(
                decision=DecisionErrorDiscord.REINTENTAR,
                retraso_segundos=_retraso_exponencial(intento),
                codigo_http=error.status,
                motivo=error.text or str(error),
            )

        return EvaluacionErrorDiscord(
            decision=DecisionErrorDiscord.BLOQUEAR,
            retraso_segundos=None,
            codigo_http=error.status,
            motivo=error.text or str(error),
        )

    if isinstance(error, (aiohttp.ClientError, asyncio.TimeoutError, OSError)):
        return EvaluacionErrorDiscord(
            decision=DecisionErrorDiscord.REINTENTAR,
            retraso_segundos=_retraso_exponencial(intento),
            codigo_http=None,
            motivo=str(error),
        )

    return None


RetryHandler = Callable[[OkoBot, TareaSyncDiscord], Awaitable[None]]
MANEJADORES_SYNC_DISCORD: dict[str, RetryHandler] = {}


async def procesar_tareas_sync_discord(
    bot: OkoBot,
    manejadores: Mapping[str, RetryHandler],
    limite: int = 25,
    duracion_lease: float = 300,
) -> int:
    if limite < 1:
        raise ValueError("El límite debe ser mayor o igual a uno.")
    if duracion_lease <= 0:
        raise ValueError("La duración del lease debe ser positiva.")

    repositorio = bot.bd.tareas_sync_discord
    candidatas = repositorio.obtener_tareas_listas(limite=limite)
    procesadas = 0

    for candidata in candidatas:
        tarea = repositorio.reclamar_tarea(
            id_tarea=candidata.id_tarea,
            duracion_lease=duracion_lease,
        )
        if tarea is None:
            continue

        manejador = manejadores.get(tarea.accion)
        if manejador is None:
            actualizada = repositorio.marcar_requiere_intervencion(
                id_tarea=tarea.id_tarea,
                estado=EstadoTareaSyncDiscord.BLOQUEADA,
                tipo_error="HandlerNotRegistered",
                codigo_http=None,
                mensaje_error=f"No existe un manejador para la acción '{tarea.accion}'.",
            )
            if not actualizada:
                raise RuntimeError(
                    f"No se pudo bloquear la tarea de sincronización {tarea.id_tarea}."
                )
            bot_logger.error(
                f"La tarea de sincronización {tarea.id_tarea} quedó bloqueada: "
                f"no existe un manejador para '{tarea.accion}'."
            )
            procesadas += 1
            continue

        try:
            await manejador(bot, tarea)
        except (
            TimeoutError,
            RateLimited,
            HTTPException,
            aiohttp.ClientError,
            OSError,
        ) as error:
            evaluacion = evaluar_error_discord(error, intento=tarea.intentos)
            if evaluacion is None:
                raise

            if evaluacion.decision is DecisionErrorDiscord.REINTENTAR:
                if evaluacion.retraso_segundos is None:
                    raise RuntimeError(
                        f"El error reintentable de la tarea {tarea.id_tarea} "
                        "no incluyó un retraso."
                    ) from error
                actualizada = repositorio.programar_reintento(
                    id_tarea=tarea.id_tarea,
                    retraso_segundos=evaluacion.retraso_segundos,
                    tipo_error=type(error).__name__,
                    codigo_http=evaluacion.codigo_http,
                    mensaje_error=evaluacion.motivo,
                )
            else:
                estado = (
                    EstadoTareaSyncDiscord.BLOQUEADA
                    if evaluacion.decision is DecisionErrorDiscord.BLOQUEAR
                    else EstadoTareaSyncDiscord.REQUIERE_RECONCILIACION
                )
                actualizada = repositorio.marcar_requiere_intervencion(
                    id_tarea=tarea.id_tarea,
                    estado=estado,
                    tipo_error=type(error).__name__,
                    codigo_http=evaluacion.codigo_http,
                    mensaje_error=evaluacion.motivo,
                )
            if not actualizada:
                raise RuntimeError(
                    f"No se pudo guardar la decisión de reintento para la tarea "
                    f"{tarea.id_tarea}."
                ) from error
            if evaluacion.decision is DecisionErrorDiscord.REINTENTAR:
                bot_logger.warning(
                    f"La tarea de sincronización {tarea.id_tarea} se reintentará "
                    f"en {evaluacion.retraso_segundos:.2f} segundos: "
                    f"{evaluacion.motivo}"
                )
            else:
                bot_logger.error(
                    f"La tarea de sincronización {tarea.id_tarea} requiere "
                    f"intervención ({evaluacion.decision.value}): "
                    f"{evaluacion.motivo}"
                )
        else:
            if not repositorio.marcar_completada(id_tarea=tarea.id_tarea):
                raise RuntimeError(
                    f"No se pudo marcar como completada la tarea {tarea.id_tarea}."
                )

        procesadas += 1

    return procesadas
