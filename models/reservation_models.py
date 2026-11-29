from dataclasses import dataclass
from datetime import date
from enum import Enum, StrEnum

from discord import Attachment


class EstadoReserva(StrEnum):
    ACTIVA = "activa"
    POR_EXPIRAR = "por_expirar"
    VENCIDA = "vencida"


class EstadoServicioReservaCrear(Enum):
    SUCCESS = "success"
    WARNING_CHECK = "WARNING_CHECK"
    ERROR_REPEATED = "ERROR_REPEATED"
    ERROR_NOT_FOUND = "ERROR_NOT_FOUND"
    ERROR_NOT_IMAGE = "ERROR_NOT_IMAGE"
    ERROR_NO_SLOTS = "ERROR_NO_SLOTS"
    ERROR_ALL_RECORDS = "ERROR_ALL_RECORDS"


@dataclass
class SolicitudReserva:
    id_usuario: int

    nombre_personaje: str
    id_obra: int
    nombre_obra: str
    imagen: Attachment

    id_canal_esperado: int

    fecha_reserva: date
    fecha_expiracion: date

    autor_nombre: str | None = None
    autor_icono_url: str | None = None

    # posible duplicado
    nombre_duplicado: str | None = None
    autor_duplicado: str | None = None


@dataclass
class ResultadoServicioCrearReserva:
    estado: EstadoServicioReservaCrear
    solicitud: SolicitudReserva | None

    def __post_init__(self):
        if (
            self.estado is EstadoServicioReservaCrear.SUCCESS
            or self.estado is EstadoServicioReservaCrear.WARNING_CHECK
        ) and not self.solicitud:
            raise ValueError("Una reserva posible debe contener su objeto de solicitud")

        if (
            not (
                self.estado is EstadoServicioReservaCrear.SUCCESS
                or self.estado is EstadoServicioReservaCrear.WARNING_CHECK
            )
            and self.solicitud
        ):
            raise ValueError(
                "Un error de validación no puede contener una posible solicitud"
            )


@dataclass
class ReservaNueva:
    id_propietario: int
    nombre_personaje: str
    id_obra: int

    fecha_reserva: date
    fecha_expiracion: date
    estado: EstadoReserva

    enlace_imagen: str
    id_hilo: int


@dataclass
class DatosReserva:
    id_reserva: int
    id_propietario: int

    nombre_personaje: str
    id_obra: int
    nombre_obra: str

    fecha_reserva: date
    fecha_expiracion: date
    estado: EstadoReserva

    enlace_imagen: str
    id_hilo: int
    id_mensaje: int | None

    autor_nombre: str
    autor_icono_url: str | None
