from discord import Color, Embed

from models.reservation_models import (
    DatosReserva,
    EstadoReserva,
    EstadoServicioReservaCrear,
    ResultadoServicioCrearReserva,
)
from utils.time_utils import fecha_a_str

RESERVATION_COLOR = {
    EstadoReserva.ACTIVA: Color.green(),
    EstadoReserva.POR_EXPIRAR: Color.orange(),
    EstadoReserva.VENCIDA: Color.red(),
}

RESERVATION_AVAILABLE = {
    "SUCCESS": Color.brand_green(),
    "WARNING": Color.gold(),
    "ERROR": Color.brand_red(),
}


def embed_reserva(reserva: DatosReserva) -> Embed:
    embed = Embed(
        title=reserva.nombre_personaje, color=RESERVATION_COLOR[reserva.estado]
    )

    embed.description = (
        f"- **__Estado__**: {reserva.estado.value.replace('_', ' ').title()}\n"
        f"- **Fecha de reserva**: {fecha_a_str(reserva.fecha_reserva)}\n"
        f"- **Fecha de expiración**: {fecha_a_str(reserva.fecha_expiracion)}"
    )

    embed.set_author(name=reserva.autor_nombre, icon_url=reserva.autor_icono_url)

    embed.set_footer(text=f"Reserva #{reserva.id_reserva}")

    embed.set_image(url=reserva.enlace_imagen)

    return embed


def embed_reserva_crear_inicial(resultado: ResultadoServicioCrearReserva) -> Embed:
    if resultado.estado == EstadoServicioReservaCrear.SUCCESS and resultado.solicitud:
        embed = Embed(
            color=RESERVATION_AVAILABLE["SUCCESS"], title="¿Confirmar reserva?"
        )
        embed.description = (
            "No hay ningún problema, puedes continuar.\n\n"
            f"- Personaje: {resultado.solicitud.nombre_personaje}\n"
            f"- Obra de destino: {resultado.solicitud.nombre_obra}\n"
            f"- Expira en: {fecha_a_str(resultado.solicitud.fecha_expiracion)}"
        )
        embed.set_thumbnail(url=resultado.solicitud.imagen.url)

    elif (
        resultado.estado == EstadoServicioReservaCrear.WARNING_CHECK
        and resultado.solicitud
    ):
        embed = Embed(
            color=RESERVATION_AVAILABLE["WARNING"], title="¿Confirmar reserva?"
        )
        embed.description = (
            "Tu reserva:\n\n"
            f"- Personaje: {resultado.solicitud.nombre_personaje}\n"
            f"- Obra de destino: {resultado.solicitud.nombre_obra}\n"
            f"- Expira en: {fecha_a_str(resultado.solicitud.fecha_expiracion)}"
            f"\n\n Una reserva a nombre de `{resultado.solicitud.nombre_duplicado}` creada por <@{resultado.solicitud.autor_duplicado}>\n"
            "podría referenciar al mismo personaje que tú, revisa antes de continuar. "
        )
        embed.set_thumbnail(url=resultado.solicitud.imagen.url)

    else:
        embed = Embed(color=RESERVATION_AVAILABLE["ERROR"], title="No se pudo reservar")
        if resultado.estado == EstadoServicioReservaCrear.ERROR_NOT_FOUND:
            embed.description = "Has ingresado una obra que no existe, reintenta con otra opción o elige Info y Solicitudes para que la creen después."
        elif resultado.estado == EstadoServicioReservaCrear.ERROR_NOT_IMAGE:
            embed.description = (
                "El archivo adjunto no es una imagen o GIF, sólo esos son admitidos."
            )
        elif resultado.estado == EstadoServicioReservaCrear.ERROR_REPEATED:
            embed.description = (
                "Este personaje ya está tomado, verifica de nuevo los disponibles"
            )
        elif resultado.estado == EstadoServicioReservaCrear.ERROR_NO_SLOTS:
            embed.description = (
                "No tienes espacios de reserva disponibles, libera una reserva o ficha."
            )
        elif resultado.estado == EstadoServicioReservaCrear.ERROR_ALL_RECORDS:
            embed.description = "No puedes reservar sin espacio de ficha disponible."
    return embed
