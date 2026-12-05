from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class EstadoTareaSyncDiscord(StrEnum):
    PENDIENTE = "pendiente"
    PROCESANDO = "procesando"
    BLOQUEADA = "bloqueada"
    REQUIERE_RECONCILIACION = "requiere_reconciliacion"
    COMPLETADA = "completada"


@dataclass(frozen=True)
class TareaSyncDiscord:
    id_tarea: int
    accion: str
    payload: dict[str, Any]
    estado: EstadoTareaSyncDiscord
    intentos: int
    siguiente_intento: float
    lease_hasta: float | None
    clave_deduplicacion: str | None
    ultimo_error_tipo: str | None
    ultimo_codigo_http: int | None
    ultimo_error: str | None
