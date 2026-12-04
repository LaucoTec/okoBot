from dataclasses import dataclass, field
from sqlite3 import Error

from config import OkoBot
from db.repos import RepoReservas
from logs.loggers import bot_logger, db_logger
from models.db_models import SincronizacionReserva
from models.reservation_models import DatosReserva, EstadoReserva
from services.reservation_services import (
    intentar_sincronizar_mensaje_reserva,
    obtener_datos_reserva,
)
from utils.time_utils import fecha_iso_a_fecha, obtener_fecha_cdmx


@dataclass
class CambioEstadoReserva:
    id_reserva: int
    estado_actual: EstadoReserva
    estado_nuevo: EstadoReserva
    nombre_reserva: str
    fecha_expiracion: str
    datos_reserva: DatosReserva | None = None


@dataclass
class ResultadoActualizacionEstado:
    reservas_por_expirar: list[CambioEstadoReserva]
    reservas_vencidas: list[CambioEstadoReserva]
    reservas_por_sincronizar: list[CambioEstadoReserva]
    reservas_sincronizacion_pendiente: list[CambioEstadoReserva] = field(
        default_factory=list
    )


def _determinar_nuevo_estado(
    fecha_expiracion: str, estado_actual: EstadoReserva
) -> EstadoReserva:
    fecha_exp = fecha_iso_a_fecha(fecha_expiracion)
    fecha_actual = obtener_fecha_cdmx().date()

    if estado_actual in {
        EstadoReserva.CANCELADA,
        EstadoReserva.VENCIDA,
        EstadoReserva.CONGELADA,
    }:
        return estado_actual

    if fecha_actual > fecha_exp:
        return EstadoReserva.VENCIDA

    elif fecha_actual == fecha_exp:
        return EstadoReserva.POR_EXPIRAR
    else:
        return EstadoReserva(estado_actual)


def detectar_cambios_estado_reserva(bd: RepoReservas) -> ResultadoActualizacionEstado:
    reservas = bd.obtener_reservas()
    resultado = ResultadoActualizacionEstado(
        reservas_por_expirar=[],
        reservas_vencidas=[],
        reservas_por_sincronizar=[],
        reservas_sincronizacion_pendiente=[],
    )

    for reserva in reservas:
        estado_actual = EstadoReserva(reserva["estado"])
        if estado_actual in {
            EstadoReserva.CANCELADA,
            EstadoReserva.VENCIDA,
            EstadoReserva.CONGELADA,
        }:
            if reserva["sincronizado"] == SincronizacionReserva.DESINCRONIZADO:
                resultado.reservas_por_sincronizar.append(
                    CambioEstadoReserva(
                        id_reserva=reserva["id_reserva"],
                        estado_actual=estado_actual,
                        estado_nuevo=estado_actual,
                        nombre_reserva=reserva["nombre_personaje"],
                        fecha_expiracion=reserva["fecha_expiracion"],
                    )
                )
            continue

        nuevo_estado = _determinar_nuevo_estado(
            fecha_expiracion=reserva["fecha_expiracion"], estado_actual=estado_actual
        )

        if (
            reserva["sincronizado"] == SincronizacionReserva.DESINCRONIZADO
            and reserva["id_mensaje"] is None
            and nuevo_estado is not EstadoReserva.VENCIDA
        ):
            bot_logger.warning(
                f"La reserva {reserva['id_reserva']} sigue pendiente de publicarse; se omite la actualización de estado."
            )
            continue

        if nuevo_estado != estado_actual:
            cambio = CambioEstadoReserva(
                id_reserva=reserva["id_reserva"],
                estado_actual=estado_actual,
                estado_nuevo=nuevo_estado,
                nombre_reserva=reserva["nombre_personaje"],
                fecha_expiracion=reserva["fecha_expiracion"],
            )
            if nuevo_estado == EstadoReserva.POR_EXPIRAR:
                resultado.reservas_por_expirar.append(cambio)
            elif nuevo_estado == EstadoReserva.VENCIDA:
                resultado.reservas_vencidas.append(cambio)
            continue

        if reserva["sincronizado"] == SincronizacionReserva.DESINCRONIZADO:
            resultado.reservas_por_sincronizar.append(
                CambioEstadoReserva(
                    id_reserva=reserva["id_reserva"],
                    estado_actual=estado_actual,
                    estado_nuevo=estado_actual,
                    nombre_reserva=reserva["nombre_personaje"],
                    fecha_expiracion=reserva["fecha_expiracion"],
                )
            )

    return resultado


async def actualizar_mensajes_estado_reserva(
    reservas: ResultadoActualizacionEstado, bot: OkoBot
) -> ResultadoActualizacionEstado:
    """
    Actualiza los mensajes de las reservas que cambiaron de estado.
    Retorna la cantidad de reservas cuyo mensaje no pudo actualizarse.
    """

    cambios = (
        reservas.reservas_por_expirar
        + reservas.reservas_vencidas
        + reservas.reservas_por_sincronizar
    )
    ids_por_sincronizar = {
        cambio.id_reserva for cambio in reservas.reservas_por_sincronizar
    }
    por_expirar = []
    vencidas = []
    sincronizadas = []
    pendientes = []

    for cambio in cambios:
        datos_reserva = cambio.datos_reserva
        if datos_reserva is None:
            datos_reserva = await obtener_datos_reserva(
                bot=bot,
                id_reserva=cambio.id_reserva,
            )

        if datos_reserva is None:
            bot_logger.error(
                f"No se pudo recuperar los datos de la reserva con ID {cambio.id_reserva} para actualizar su mensaje."
            )
            continue
        if datos_reserva.id_mensaje is None:
            bot_logger.warning(
                f"La reserva con ID {cambio.id_reserva} no tiene un mensaje asociado; se omite la sincronización."
            )
            if cambio.estado_nuevo is EstadoReserva.VENCIDA:
                vencidas.append(cambio)
                continue
            try:
                guardada = bot.bd.reservas.actualizar_sincronizacion_reserva(
                    id_reserva=cambio.id_reserva,
                    nuevo_estado=SincronizacionReserva.SIN_ID_MENSAJE,
                )
            except Error:
                db_logger.error(
                    f"No se pudo guardar que la reserva {cambio.id_reserva} carece de mensaje.",
                    exc_info=True,
                )
                continue

            if not guardada:
                bot_logger.error(
                    f"No se encontró la reserva {cambio.id_reserva} para guardar que carece de mensaje."
                )
            continue

        if not await intentar_sincronizar_mensaje_reserva(
            bot=bot, reserva=datos_reserva
        ):
            if cambio.estado_nuevo is EstadoReserva.VENCIDA:
                vencidas.append(cambio)
                pendientes.append(cambio)
            continue

        if cambio.estado_nuevo is EstadoReserva.VENCIDA:
            vencidas.append(cambio)
            continue

        try:
            guardada = bot.bd.reservas.marcar_reserva_sincronizada_si_sigue_igual(
                id_reserva=cambio.id_reserva,
                id_mensaje=datos_reserva.id_mensaje,
                estado=datos_reserva.estado,
                fecha_expiracion=datos_reserva.fecha_expiracion.isoformat(),
            )
        except Error:
            db_logger.error(
                f"No se pudo actualizar la sincronización de la reserva con ID {cambio.id_reserva}.",
                exc_info=True,
            )
            continue

        if not guardada:
            bot_logger.error(
                f"La reserva {cambio.id_reserva} cambió mientras se "
                "actualizaba su mensaje; se conservará pendiente de sincronización."
            )
            try:
                pendiente = bot.bd.reservas.actualizar_sincronizacion_reserva(
                    id_reserva=cambio.id_reserva,
                    nuevo_estado=SincronizacionReserva.DESINCRONIZADO,
                )
            except Error:
                db_logger.error(
                    f"No se pudo dejar pendiente la sincronización de la "
                    f"reserva {cambio.id_reserva}.",
                    exc_info=True,
                )
            else:
                if not pendiente:
                    bot_logger.error(
                        f"No se encontró la reserva {cambio.id_reserva} para "
                        "dejar pendiente su sincronización."
                    )
            continue

        if cambio.id_reserva in ids_por_sincronizar:
            sincronizadas.append(cambio)
        elif cambio.estado_nuevo == EstadoReserva.POR_EXPIRAR:
            por_expirar.append(cambio)

    return ResultadoActualizacionEstado(
        reservas_por_expirar=por_expirar,
        reservas_vencidas=vencidas,
        reservas_por_sincronizar=sincronizadas,
        reservas_sincronizacion_pendiente=pendientes,
    )
