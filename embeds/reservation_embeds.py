from discord import Color, Embed, Member, User

from embeds.embed_base import (
    AccionesLogs,
    generico_advertencia,
    generico_error,
    generico_exito,
    generico_log,
)
from models.reservation_models import (
    DatosReserva,
    EjecucionReservaCrear,
    EjecucionReservaEliminar,
    EjecucionReservaMover,
    EjecucionReservaRenovar,
    EstadoEjecucionReservaEliminar,
    EstadoEjecucionReservaMover,
    EstadoEjecucionReservaRenovar,
    EstadoReserva,
    EstadoReservaCrearConfirmar,
    EstadoServicioReservaCrear,
    EstadoServicioReservaEliminar,
    ResultadoServicioCrearReserva,
    ResultadoServicioEliminarReserva,
    SolicitudReserva,
)
from utils.time_utils import fecha_a_str

RESERVATION_COLOR = {
    EstadoReserva.ACTIVA: Color.green(),
    EstadoReserva.POR_EXPIRAR: Color.orange(),
    EstadoReserva.VENCIDA: Color.red(),
    EstadoReserva.CANCELADA: Color.dark_red(),
    EstadoReserva.CONGELADA: Color.blue(),
}

RESERVATION_AVAILABLE = {
    "SUCCESS": Color.brand_green(),
    "WARNING": Color.gold(),
}


def embed_reserva(reserva: DatosReserva) -> Embed:
    embed = Embed(
        title=reserva.nombre_personaje, color=RESERVATION_COLOR[reserva.estado]
    )

    if (
        reserva.estado == EstadoReserva.ACTIVA
        or reserva.estado == EstadoReserva.POR_EXPIRAR
        or reserva.estado == EstadoReserva.VENCIDA
    ):
        embed.description = (
            f"- **__Estado__**: {reserva.estado.value.replace('_', ' ').title()}\n"
            f"- **Fecha de reserva**: {fecha_a_str(reserva.fecha_reserva)}\n"
            f"- **Fecha de expiración**: {fecha_a_str(reserva.fecha_expiracion)}"
        )
    elif reserva.estado == EstadoReserva.CANCELADA:
        embed.description = f"Reserva cancelada el {fecha_a_str(reserva.fecha_estado)}"
    elif reserva.estado == EstadoReserva.CONGELADA:
        embed.description = (
            f"- **__Estado__**: {reserva.estado.value}\n\n"
            "Esta apariencia está bajo revisión."
        )

    embed.set_author(name=reserva.autor_nombre, icon_url=reserva.autor_icono_url)

    embed.set_footer(text=f"Reserva #{reserva.id_reserva}")

    embed.set_image(url=reserva.enlace_imagen)

    return embed


def embed_reserva_crear(resultado: ResultadoServicioCrearReserva) -> Embed:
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
        if resultado.estado == EstadoServicioReservaCrear.ERROR_NOT_FOUND:
            descripcion = "Has ingresado una obra que no existe, reintenta con otra opción o elige Info y Solicitudes para que la creen después."
        elif resultado.estado == EstadoServicioReservaCrear.ERROR_NOT_IMAGE:
            descripcion = (
                "El archivo adjunto no es una imagen o GIF, sólo esos son admitidos."
            )
        elif resultado.estado == EstadoServicioReservaCrear.ERROR_REPEATED:
            descripcion = (
                "Este personaje ya está tomado, verifica de nuevo los disponibles"
            )
        elif resultado.estado == EstadoServicioReservaCrear.ERROR_NO_SLOTS:
            descripcion = (
                "No tienes espacios de reserva disponibles, libera una reserva o ficha."
            )
        elif resultado.estado == EstadoServicioReservaCrear.ERROR_ALL_RECORDS:
            descripcion = "No puedes reservar sin espacio de ficha disponible."

        embed = generico_error(comando="/reserva crear", motivo=descripcion)

    return embed


def embed_reserva_crear_resultado(resultado: EjecucionReservaCrear) -> Embed:
    if resultado.estado == EstadoReservaCrearConfirmar.CONFIRMED:
        embed = generico_exito(mensaje="La reserva se ha creado correctamente.")
    elif resultado.estado == EstadoReservaCrearConfirmar.DUPLICATE:
        embed = generico_error(
            comando="/reserva crear",
            motivo="Parece que te ganaron la reserva mientras confirmabas.",
        )
    elif resultado.estado == EstadoReservaCrearConfirmar.FAILED_BEFORE_DATABASE:
        embed = generico_error(
            comando="/reserva crear",
            motivo="No se pudo completar la reserva, inténtalo de nuevo más tarde.",
        )
    elif resultado.estado == EstadoReservaCrearConfirmar.PENDING_DISCORD_SYNC:
        embed = generico_error(
            comando="/reserva crear",
            motivo=(
                "La reserva se ha creado, pero no se pudo sincronizar con Discord. "
                "Es posible que la reserva no aparezca en el canal de reservas. "
                "Si no aparece, contacta a un archivista para que la sincronice manualmente."
            ),
        )

    return embed


def embed_reserva_crear_log(
    resultado: EjecucionReservaCrear, autor: User | Member
) -> Embed:
    if (
        resultado.estado is not EstadoReservaCrearConfirmar.CONFIRMED
        or resultado.id_reserva is None
        or resultado.id_mensaje is None
    ):
        raise ValueError("El log de creación requiere una reserva confirmada.")

    solicitud: SolicitudReserva = resultado.solicitud
    descripcion = (
        f"- **Personaje:** {solicitud.nombre_personaje}\n"
        f"- **Canal destino:** <#{solicitud.id_canal_esperado}>\n"
        f"- **Mensaje:** {resultado.id_mensaje}\n"
        f"- **Expira en:** {fecha_a_str(solicitud.fecha_expiracion)}"
    )
    return generico_log(
        accion=AccionesLogs.CREATE,
        titulo=f"Nueva reserva para la obra {solicitud.nombre_obra}",
        descripcion=descripcion,
        autor=autor,
        id_operacion=resultado.id_reserva,
        miniatura=solicitud.imagen.url,
    )


def embed_reserva_eliminar_resultado(
    resultado: EjecucionReservaEliminar | None,
) -> Embed:
    if resultado is None:
        return generico_error(
            comando="/reservas eliminar_veri",
            motivo="No se encontró una reserva cancelable con ese nombre.",
        )

    if resultado.estado == EstadoEjecucionReservaEliminar.CANCELLED_AND_SYNCED:
        embed = generico_exito(mensaje="La reserva se ha cancelado correctamente.")

    elif resultado.estado == EstadoEjecucionReservaEliminar.CANCELLED_PENDING_SYNC:
        embed = generico_advertencia(
            mensaje=(
                "La reserva se ha cancelado correctamente, pero no se pudo sincronizar con Discord.\n"
                "Es posible que la reserva aún aparezca en el canal de reservas sin cambios.\n\n"
                "Notifica al staff sobre esto."
            ),
            titulo="Reserva cancelada con detalle",
        )
    elif resultado.estado == EstadoEjecucionReservaEliminar.CANCELLED_WITHOUT_MESSAGE:
        embed = generico_advertencia(
            mensaje=(
                "La reserva se ha cancelado correctamente, pero parece que no tenía un mensaje en Discord asociado. \n\n"
                "Notifica al staff sobre esto."
            ),
            titulo="Reserva cancelada con detalle",
        )
    elif resultado.estado == EstadoEjecucionReservaEliminar.NOT_CANCELLABLE:
        embed = generico_error(
            comando="/reserva eliminar",
            motivo="No se encontró una reserva cancelable con ese nombre.",
        )

    return embed


def embed_reserva_renovar(resultado: EjecucionReservaRenovar) -> Embed:
    if resultado.estado is EstadoEjecucionReservaRenovar.NOT_RENEWABLE:
        return generico_error(
            comando="/reservas renovar",
            motivo="No se encontró una reserva renovable de tu propiedad.",
        )

    reserva = resultado.reserva
    if reserva is None:
        raise ValueError("El resultado de renovación requiere los datos de la reserva.")

    nueva_expiracion = fecha_a_str(reserva.fecha_expiracion)
    if resultado.estado is EstadoEjecucionReservaRenovar.RENEWED_AND_SYNCED:
        return generico_exito(
            mensaje=(
                f"La reserva **{reserva.nombre_personaje}** se renovó correctamente. "
                f"Nueva fecha de expiración: **{nueva_expiracion}**."
            )
        )

    if resultado.estado is EstadoEjecucionReservaRenovar.RENEWED_PENDING_SYNC:
        return generico_advertencia(
            titulo="Reserva renovada con sincronización pendiente",
            mensaje=(
                f"La reserva **{reserva.nombre_personaje}** se renovó hasta "
                f"**{nueva_expiracion}**, pero no se pudo actualizar su mensaje. "
                "La tarea automática volverá a intentarlo."
            ),
        )

    return generico_advertencia(
        titulo="Reserva renovada sin mensaje asociado",
        mensaje=(
            f"La reserva **{reserva.nombre_personaje}** se renovó hasta "
            f"**{nueva_expiracion}**, pero no tenía un mensaje de Discord asociado."
        ),
    )


def embed_reserva_mover_resultado(resultado: EjecucionReservaMover) -> Embed:
    if resultado.estado in {
        EstadoEjecucionReservaMover.MOVED,
        EstadoEjecucionReservaMover.MOVED_WITH_OLD_MESSAGE_PENDING,
    }:
        if resultado.reserva is None or resultado.nombre_obra_destino is None:
            raise ValueError("El traslado completado requiere los datos de la reserva.")

        if (
            resultado.estado
            is EstadoEjecucionReservaMover.MOVED_WITH_OLD_MESSAGE_PENDING
        ):
            return generico_advertencia(
                titulo="Reserva trasladada con detalle",
                mensaje=(
                    f"**{resultado.reserva.nombre_personaje}** se trasladó a "
                    f"**{resultado.nombre_obra_destino}**, pero no se pudo eliminar "
                    "la publicación anterior. Notifica al staff para quitar el duplicado."
                ),
            )

        return generico_exito(
            mensaje=(
                f"**{resultado.reserva.nombre_personaje}** se trasladó a "
                f"**{resultado.nombre_obra_destino}** correctamente."
            )
        )

    if resultado.estado is EstadoEjecucionReservaMover.RESERVATION_NOT_FOUND:
        motivo = "No se encontró esa reserva en Info y solicitudes."
    elif resultado.estado is EstadoEjecucionReservaMover.INVALID_DESTINATION:
        motivo = "Elige una obra existente distinta de Info y solicitudes."
    elif resultado.estado is EstadoEjecucionReservaMover.DESTINATION_UNAVAILABLE:
        motivo = (
            f"No se pudo acceder al canal de la obra "
            f"**{resultado.nombre_obra_destino or 'indicada'}**."
        )
    elif resultado.estado is EstadoEjecucionReservaMover.POST_FAILED:
        motivo = "No se pudo publicar la reserva en el canal de destino."
    elif resultado.estado is EstadoEjecucionReservaMover.DATABASE_FAILED:
        motivo = "No se pudo guardar el traslado; la reserva original no se modificó."
    else:
        motivo = (
            "La reserva cambió durante el traslado y no se modificó su ubicación. "
            "Vuelve a intentarlo."
        )

    if resultado.limpieza_destino_pendiente:
        motivo += (
            f" La publicación nueva (mensaje {resultado.id_mensaje_destino}) no pudo "
            f"eliminarse del canal {resultado.id_hilo_destino}; requiere limpieza manual."
        )
    return generico_error(comando="/reservas mover", motivo=motivo)


def embed_reserva_mover_log(
    resultado: EjecucionReservaMover, autor: User | Member
) -> Embed:
    if (
        resultado.estado
        not in {
            EstadoEjecucionReservaMover.MOVED,
            EstadoEjecucionReservaMover.MOVED_WITH_OLD_MESSAGE_PENDING,
        }
        or resultado.reserva is None
        or resultado.nombre_obra_origen is None
        or resultado.id_hilo_origen is None
        or resultado.nombre_obra_destino is None
        or resultado.id_hilo_destino is None
        or resultado.id_mensaje_destino is None
    ):
        raise ValueError("El log requiere un traslado de reserva completado.")

    mensaje_origen = (
        str(resultado.id_mensaje_origen)
        if resultado.id_mensaje_origen is not None
        else "No asociado"
    )
    if resultado.id_mensaje_origen is None:
        estado_origen = "No había mensaje asociado"
    elif resultado.estado is EstadoEjecucionReservaMover.MOVED:
        estado_origen = "Eliminada o ya no existía"
    else:
        estado_origen = "Pendiente de eliminar; requiere limpieza manual"
    descripcion = (
        f"- **Personaje:** {resultado.reserva.nombre_personaje}\n"
        f"- **Propietario:** <@{resultado.reserva.id_propietario}> "
        f"(ID {resultado.reserva.id_propietario})\n"
        f"- **Archivista:** <@{autor.id}> (ID {autor.id})\n"
        f"- **Obra original:** {resultado.nombre_obra_origen}\n"
        f"- **Canal original:** <#{resultado.id_hilo_origen}>\n"
        f"- **Mensaje original:** {mensaje_origen}\n"
        f"- **Estado del mensaje original:** {estado_origen}\n"
        f"- **Obra nueva:** {resultado.nombre_obra_destino}\n"
        f"- **Canal nuevo:** <#{resultado.id_hilo_destino}>\n"
        f"- **Mensaje nuevo:** {resultado.id_mensaje_destino}\n"
        "- **Motivo:** La obra correcta se creó después de registrar la reserva "
        "en Info y solicitudes."
    )
    return generico_log(
        accion=AccionesLogs.EDIT,
        titulo="Reserva trasladada a su obra",
        descripcion=descripcion,
        autor=autor,
        id_operacion=resultado.reserva.id_reserva,
        miniatura=resultado.reserva.enlace_imagen,
    )


def embed_reserva_renovar_log(
    resultado: EjecucionReservaRenovar, autor: User | Member
) -> Embed:
    if (
        resultado.estado is EstadoEjecucionReservaRenovar.NOT_RENEWABLE
        or resultado.reserva is None
    ):
        raise ValueError("El log requiere una reserva renovada.")

    reserva = resultado.reserva
    if resultado.estado is EstadoEjecucionReservaRenovar.RENEWED_AND_SYNCED:
        estado_sincronizacion = "Sincronizada"
    elif resultado.estado is EstadoEjecucionReservaRenovar.RENEWED_PENDING_SYNC:
        estado_sincronizacion = "Pendiente de sincronización"
    else:
        estado_sincronizacion = "Sin mensaje asociado"

    mensaje = (
        str(reserva.id_mensaje)
        if reserva.id_mensaje is not None
        else "No asociado"
    )
    descripcion = (
        f"- **Personaje:** {reserva.nombre_personaje}\n"
        f"- **Obra:** {reserva.nombre_obra}\n"
        f"- **Propietario:** <@{reserva.id_propietario}> (ID {reserva.id_propietario})\n"
        f"- **Canal:** <#{reserva.id_hilo}>\n"
        f"- **Mensaje:** {mensaje}\n"
        f"- **Renovada el:** {fecha_a_str(reserva.fecha_reserva)}\n"
        f"- **Nueva expiración:** {fecha_a_str(reserva.fecha_expiracion)}\n"
        f"- **Sincronización:** {estado_sincronizacion}"
    )
    return generico_log(
        accion=AccionesLogs.EDIT,
        titulo="Reserva renovada",
        descripcion=descripcion,
        autor=autor,
        id_operacion=reserva.id_reserva,
        miniatura=reserva.enlace_imagen,
    )


def embed_reserva_eliminar_log(
    reserva: DatosReserva,
    autor: User | Member | None = None,
    sincronizacion_reintentada: bool = False,
    sincronizacion_pendiente: bool = False,
) -> Embed:
    if reserva.estado is not EstadoReserva.CANCELADA:
        raise ValueError("El log requiere una reserva cancelada.")

    mensaje = str(reserva.id_mensaje) if reserva.id_mensaje is not None else "No asociado"
    descripcion = (
        f"- **Personaje:** {reserva.nombre_personaje}\n"
        f"- **Obra:** {reserva.nombre_obra}\n"
        f"- **Propietario:** <@{reserva.id_propietario}> (ID {reserva.id_propietario})\n"
        f"- **Canal:** <#{reserva.id_hilo}>\n"
        f"- **Mensaje:** {mensaje}\n"
        f"- **Cancelada el:** {fecha_a_str(reserva.fecha_estado)}"
    )
    if sincronizacion_reintentada:
        descripcion += "\n- **Sincronización:** Completada tras reintento automático"
    elif sincronizacion_pendiente:
        descripcion += "\n- **Sincronización:** Pendiente de actualización del mensaje"
    return generico_log(
        accion=AccionesLogs.EDIT,
        titulo=(
            "Sincronización de cancelación completada"
            if sincronizacion_reintentada
            else (
                "Reserva cancelada; sincronización pendiente"
                if sincronizacion_pendiente
                else "Reserva cancelada"
            )
        ),
        descripcion=descripcion,
        autor=autor,
        id_operacion=reserva.id_reserva,
        miniatura=reserva.enlace_imagen,
    )


def embed_reserva_eliminar_veri_log(
    resultado: EjecucionReservaEliminar,
    autor: User | Member,
    motivo: str,
) -> Embed:
    if resultado.estado is EstadoEjecucionReservaEliminar.NOT_CANCELLABLE:
        raise ValueError("El log requiere una reserva cancelada.")

    reserva = resultado.reserva
    if resultado.estado is EstadoEjecucionReservaEliminar.CANCELLED_AND_SYNCED:
        sincronizacion = "Sincronizada"
    elif resultado.estado is EstadoEjecucionReservaEliminar.CANCELLED_PENDING_SYNC:
        sincronizacion = "Pendiente de sincronización"
    else:
        sincronizacion = "Sin mensaje asociado"

    mensaje = str(reserva.id_mensaje) if reserva.id_mensaje is not None else "No asociado"
    descripcion = (
        f"- **Personaje:** {reserva.nombre_personaje}\n"
        f"- **Obra:** {reserva.nombre_obra}\n"
        f"- **Propietario:** <@{reserva.id_propietario}> (ID {reserva.id_propietario})\n"
        f"- **Canal:** <#{reserva.id_hilo}>\n"
        f"- **Mensaje:** {mensaje}\n"
        f"- **Cancelada el:** {fecha_a_str(reserva.fecha_estado)}\n"
        f"- **Motivo:** {motivo}\n"
        f"- **Sincronización:** {sincronizacion}"
    )
    return generico_log(
        accion=AccionesLogs.EDIT,
        titulo="Reserva cancelada por Archivista",
        descripcion=descripcion,
        autor=autor,
        id_operacion=reserva.id_reserva,
        miniatura=reserva.enlace_imagen,
    )


def embed_reserva_eliminar(resultado: ResultadoServicioEliminarReserva) -> Embed:
    if resultado.estado == EstadoServicioReservaEliminar.SUCESS and resultado.reserva:
        descripcion = (
            f"- **Nombre de la reserva**: {resultado.reserva.nombre_personaje}\n"
            f"- **Obra asociada**: {resultado.reserva.nombre_obra}\n"
            f"- **Expiraba en:** {fecha_a_str(resultado.reserva.fecha_expiracion)}\n\n"
            "Esta acción no se puede revertir."
        )
        return generico_advertencia(mensaje=descripcion, titulo="¿Eliminar reserva?")

    else:
        return generico_error(
            comando="/reserva eliminar",
            motivo="La reserva proporcionada no existe o no te pertenece.",
        )
