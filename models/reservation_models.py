from dataclasses import dataclass
from datetime import date
from enum import Enum, StrEnum

from discord import Attachment


class EstadoReserva(StrEnum):
    ACTIVA = "activa"
    POR_EXPIRAR = "por_expirar"
    VENCIDA = "vencida"
    CANCELADA = "cancelada"
    CONGELADA = "congelada"


class EstadoServicioReservaCrear(Enum):
    SUCCESS = "SUCESS"
    WARNING_CHECK = "WARNING_CHECK"
    ERROR_REPEATED = "ERROR_REPEATED"
    ERROR_NOT_FOUND = "ERROR_NOT_FOUND"
    ERROR_NOT_IMAGE = "ERROR_NOT_IMAGE"
    ERROR_NO_SLOTS = "ERROR_NO_SLOTS"
    ERROR_ALL_RECORDS = "ERROR_ALL_RECORDS"


class EstadoReservaCrearConfirmar(Enum):
    CONFIRMED = "CONFIRMED"
    DUPLICATE = "DUPLICATE"
    FAILED_BEFORE_DATABASE = "FAILED_BEFORE_DATABASE"
    PENDING_DISCORD_SYNC = "PENDING_DISCORD_SYNC"


class EstadoServicioReservaEliminar(Enum):
    SUCESS = "SUCESS"
    ERROR_NOT_OWN = "ERROR_NOT_OWN"


class EstadoEjecucionReservaEliminar(Enum):
    CANCELLED_AND_SYNCED = "CANCELLED_AND_SYNCED"
    CANCELLED_PENDING_SYNC = "CANCELLED_PENDING_SYNC"
    CANCELLED_WITHOUT_MESSAGE = "CANCELLED_WITHOUT_MESSAGE"
    NOT_CANCELLABLE = "NOT_CANCELLABLE"


class EstadoEjecucionReservaRenovar(Enum):
    RENEWED_AND_SYNCED = "RENEWED_AND_SYNCED"
    RENEWED_PENDING_SYNC = "RENEWED_PENDING_SYNC"
    RENEWED_WITHOUT_MESSAGE = "RENEWED_WITHOUT_MESSAGE"
    NOT_RENEWABLE = "NOT_RENEWABLE"


class EstadoEjecucionReservaMover(Enum):
    MOVED = "MOVED"
    MOVED_WITH_OLD_MESSAGE_PENDING = "MOVED_WITH_OLD_MESSAGE_PENDING"
    RESERVATION_NOT_FOUND = "RESERVATION_NOT_FOUND"
    INVALID_DESTINATION = "INVALID_DESTINATION"
    DESTINATION_UNAVAILABLE = "DESTINATION_UNAVAILABLE"
    POST_FAILED = "POST_FAILED"
    DATABASE_FAILED = "DATABASE_FAILED"
    RESERVATION_CHANGED = "RESERVATION_CHANGED"


@dataclass
class DatosReserva:
    id_reserva: int
    id_propietario: int

    nombre_personaje: str
    id_obra: int
    nombre_obra: str

    fecha_reserva: date
    fecha_expiracion: date
    fecha_estado: date
    estado: EstadoReserva

    enlace_imagen: str
    id_hilo: int
    id_mensaje: int | None

    autor_nombre: str
    autor_icono_url: str | None


@dataclass
class EjecucionReservaMover:
    estado: EstadoEjecucionReservaMover
    reserva: DatosReserva | None = None
    nombre_obra_origen: str | None = None
    id_hilo_origen: int | None = None
    id_mensaje_origen: int | None = None
    nombre_obra_destino: str | None = None
    id_hilo_destino: int | None = None
    id_mensaje_destino: int | None = None
    limpieza_destino_pendiente: bool = False

    def __post_init__(self):
        estados_movidos = {
            EstadoEjecucionReservaMover.MOVED,
            EstadoEjecucionReservaMover.MOVED_WITH_OLD_MESSAGE_PENDING,
        }
        if self.estado in estados_movidos:
            if (
                self.reserva is None
                or self.nombre_obra_origen is None
                or self.id_hilo_origen is None
                or self.nombre_obra_destino is None
                or self.id_hilo_destino is None
                or self.id_mensaje_destino is None
            ):
                raise ValueError(
                    "Un traslado completado requiere los datos de origen y destino."
                )
            if self.reserva.id_mensaje != self.id_mensaje_destino:
                raise ValueError(
                    "La reserva trasladada debe apuntar al mensaje de destino."
                )

        if self.limpieza_destino_pendiente and self.id_mensaje_destino is None:
            raise ValueError(
                "La limpieza pendiente requiere el ID del mensaje publicado."
            )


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
class EjecucionReservaCrear:
    estado: EstadoReservaCrearConfirmar
    solicitud: SolicitudReserva
    id_reserva: int | None = None
    id_mensaje: int | None = None

    def __post_init__(self):
        if self.estado is EstadoReservaCrearConfirmar.CONFIRMED and (
            self.id_reserva is None or self.id_mensaje is None
        ):
            raise ValueError(
                "Una reserva confirmada debe tener IDs de reserva y mensaje."
            )

        if (
            self.estado is EstadoReservaCrearConfirmar.PENDING_DISCORD_SYNC
            and self.id_reserva is None
        ):
            raise ValueError(
                "Una sincronización pendiente debe tener un ID de reserva."
            )


@dataclass
class ResultadoServicioEliminarReserva:
    estado: EstadoServicioReservaEliminar
    reserva: DatosReserva | None

    def __post_init__(self):
        if self.estado == EstadoServicioReservaEliminar.SUCESS and not self.reserva:
            raise ValueError("Se necesita una reserva a eliminar.")
        elif self.estado != EstadoServicioReservaEliminar.SUCESS and self.reserva:
            raise ValueError("Un error no puede traer una reserva.")


@dataclass
class EjecucionReservaEliminar:
    estado: EstadoEjecucionReservaEliminar
    reserva: DatosReserva

    def __post_init__(self):
        if (
            self.estado
            in {
                EstadoEjecucionReservaEliminar.CANCELLED_AND_SYNCED,
                EstadoEjecucionReservaEliminar.CANCELLED_PENDING_SYNC,
                EstadoEjecucionReservaEliminar.CANCELLED_WITHOUT_MESSAGE,
            }
            and self.reserva.estado is not EstadoReserva.CANCELADA
        ):
            raise ValueError(
                "Una reserva cancelada debe conservar el estado CANCELADA."
            )

        if (
            self.estado is EstadoEjecucionReservaEliminar.CANCELLED_AND_SYNCED
            and self.reserva.id_mensaje is None
        ):
            raise ValueError(
                "Una reserva sincronizada debe tener un ID de mensaje."
            )

        if (
            self.estado is EstadoEjecucionReservaEliminar.CANCELLED_WITHOUT_MESSAGE
            and self.reserva.id_mensaje is not None
        ):
            raise ValueError(
                "Una cancelación sin mensaje no puede tener un ID de mensaje."
            )

        if (
            self.estado is EstadoEjecucionReservaEliminar.CANCELLED_PENDING_SYNC
            and self.reserva.id_mensaje is None
        ):
            raise ValueError(
                "Una sincronización pendiente debe tener un ID de mensaje."
            )


@dataclass
class EjecucionReservaRenovar:
    estado: EstadoEjecucionReservaRenovar
    reserva: DatosReserva | None

    def __post_init__(self):
        estados_renovados = {
            EstadoEjecucionReservaRenovar.RENEWED_AND_SYNCED,
            EstadoEjecucionReservaRenovar.RENEWED_PENDING_SYNC,
            EstadoEjecucionReservaRenovar.RENEWED_WITHOUT_MESSAGE,
        }

        if self.estado in estados_renovados and self.reserva is None:
            raise ValueError("Una reserva renovada debe incluir sus datos.")

        if self.estado is EstadoEjecucionReservaRenovar.NOT_RENEWABLE:
            if self.reserva is not None:
                raise ValueError("Una reserva no renovable no debe incluir datos.")
            return

        if self.reserva is None:
            return

        if self.reserva.estado is not EstadoReserva.ACTIVA:
            raise ValueError("Una reserva renovada debe quedar activa.")

        if (
            self.estado is EstadoEjecucionReservaRenovar.RENEWED_AND_SYNCED
            and self.reserva.id_mensaje is None
        ):
            raise ValueError(
                "Una reserva sincronizada debe tener un ID de mensaje."
            )

        if (
            self.estado is EstadoEjecucionReservaRenovar.RENEWED_PENDING_SYNC
            and self.reserva.id_mensaje is None
        ):
            raise ValueError(
                "Una sincronización pendiente debe tener un ID de mensaje."
            )

        if (
            self.estado is EstadoEjecucionReservaRenovar.RENEWED_WITHOUT_MESSAGE
            and self.reserva.id_mensaje is not None
        ):
            raise ValueError(
                "Una renovación sin mensaje no puede tener un ID de mensaje."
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
