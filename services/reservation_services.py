from datetime import date
from sqlite3 import SQLITE_CONSTRAINT_UNIQUE, Error, IntegrityError, Row

from discord import (
    Attachment,
    HTTPException,
    Member,
    Message,
    NotFound,
    User,
    app_commands,
)
from rapidfuzz import fuzz, process

from config import ID_LOGS_RESERVAS, ID_REPOSITORIO, OkoBot
from db.database import BaseDeDatos
from embeds.reservation_embeds import (
    embed_reserva,
    embed_reserva_crear_log,
    embed_reserva_eliminar_log,
    embed_reserva_eliminar_veri_log,
    embed_reserva_mover_log,
    embed_reserva_renovar_log,
)
from logs.loggers import audit_logger, bot_logger, db_logger
from models.db_models import SincronizacionReserva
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
from utils.discord_utils import obtener_canal_mensajes, obtener_mensaje, obtener_usuario
from utils.text_utils import normalizar_texto
from utils.time_utils import (
    fecha_fin,
    fecha_iso,
    fecha_iso_a_fecha,
    obtener_fecha_cdmx,
    timestamp_sqlite_a_cdmx,
)

TEXTO_OBRA_DEFAULT_NORMALIZADO = "solicitud"


def _obtener_obra_default(bd: BaseDeDatos) -> Row:
    obras = bd.obras.buscar_obras_por_nombre_normalizado(
        nombre_obra=TEXTO_OBRA_DEFAULT_NORMALIZADO
    )
    if len(obras) != 1:
        raise RuntimeError(
            "Se esperaba una única obra predeterminada que contuviera "
            f"'{TEXTO_OBRA_DEFAULT_NORMALIZADO}' en nombre_normalizado; "
            f"se encontraron {len(obras)}."
        )
    return obras[0]


async def obtener_datos_reserva(bot: OkoBot, id_reserva: int) -> DatosReserva | None:
    """
    Obtiene una reserva de la base de datos y construye un objeto DatosReserva
    con la información de la obra y del autor.
    """
    reserva = bot.bd.reservas.obtener_reserva_por_id(id_reserva=id_reserva)
    if reserva is None:
        return None

    obra = bot.bd.obras.obtener_obra_por_id(id_obra=reserva["id_obra"])
    if obra is None:
        return None

    autor = await obtener_usuario(bot=bot, usuario_id=reserva["id_propietario"])

    return DatosReserva(
        id_reserva=reserva["id_reserva"],
        id_propietario=reserva["id_propietario"],
        nombre_personaje=reserva["nombre_personaje"],
        id_obra=reserva["id_obra"],
        nombre_obra=obra["nombre_obra"],
        fecha_reserva=timestamp_sqlite_a_cdmx(reserva["fecha_reserva"]).date(),
        fecha_expiracion=fecha_iso_a_fecha(reserva["fecha_expiracion"]),
        fecha_estado=timestamp_sqlite_a_cdmx(reserva["fecha_estado"]).date(),
        estado=EstadoReserva(reserva["estado"]),
        enlace_imagen=reserva["enlace_imagen"],
        id_hilo=reserva["id_hilo"],
        id_mensaje=reserva["id_mensaje"],
        autor_nombre=autor.display_name if autor else "N/A",
        autor_icono_url=autor.display_avatar.url if autor else None,
    )


def servicio_rerserva_autocompletar_obra(
    bd: BaseDeDatos,
    current: str,
) -> list[app_commands.Choice[str]]:
    """Obtiene las opciones de obra según el texto ingresado.

    Args:
        bd (BaseDeDatos): Objeto de acceso a los métodos de la base
        current (str): Texto actual en el comando

    Returns:
        list[app_commands.Choice[str]]: Lista de opciones encontradas
    """
    if len(current) < 2:
        todasObras = bd.obras.obtener_obras()
    else:
        resultado = bd.buscar_obra_por_nombre_o_alias(current)
        if resultado:
            todasObras = [resultado]
        else:
            todasObras = bd.obras.buscar_obras_por_nombre_normalizado(current)

    if not todasObras:
        todasObras = [_obtener_obra_default(bd)]

    return [
        app_commands.Choice(name=obra["nombre_obra"], value=obra["nombre_obra"])
        for obra in todasObras[:25]
    ]


def servicio_reserva_autocompletar_mover(
    bd: BaseDeDatos, current: str
) -> list[app_commands.Choice[str]]:
    obra_default = _obtener_obra_default(bd)
    reservas = bd.reservas.obtener_reservas_por_obra(
        id_obra=obra_default["id_obra"]
    )
    texto = normalizar_texto(current)
    if texto:
        reservas = [
            reserva
            for reserva in reservas
            if texto in normalizar_texto(reserva["nombre_personaje"])
        ]

    return [
        app_commands.Choice(
            name=reserva["nombre_personaje"],
            value=reserva["nombre_personaje"],
        )
        for reserva in reservas[:25]
    ]


def servicio_obra_destino_autocompletar(
    bd: BaseDeDatos, current: str
) -> list[app_commands.Choice[str]]:
    if len(current) < 2:
        obras = bd.obras.obtener_obras()
    else:
        resultado = bd.buscar_obra_por_nombre_o_alias(current)
        if resultado is not None:
            obras = [resultado]
        else:
            obras = bd.obras.buscar_obras_por_nombre_normalizado(current)

    id_obra_default = _obtener_obra_default(bd)["id_obra"]
    obras = [obra for obra in obras if obra["id_obra"] != id_obra_default]
    return [
        app_commands.Choice(name=obra["nombre_obra"], value=obra["nombre_obra"])
        for obra in obras[:25]
    ]


def servicio_reserva_autocompletar_reserva(
    bd: BaseDeDatos, current: str, autor: int
) -> list[app_commands.Choice[str]]:
    todasReservas = bd.reservas.obtener_reservas_cancelables_por_usuario(
        id_propietario=autor
    )
    if len(current) < 2:
        return [
            app_commands.Choice(
                name=reserva["nombre_personaje"], value=reserva["nombre_personaje"]
            )
            for reserva in todasReservas
        ]
    else:
        resultado = [
            reserva
            for reserva in todasReservas
            if normalizar_texto(current)
            in normalizar_texto(reserva["nombre_personaje"])
        ]
        return [
            app_commands.Choice(
                name=reserva["nombre_personaje"], value=reserva["nombre_personaje"]
            )
            for reserva in resultado
        ]


def servicio_reserva_autocompletar_veri(
    bd: BaseDeDatos, current: str
) -> list[app_commands.Choice[str]]:
    reservas = bd.reservas.obtener_reservas_cancelables()
    texto = normalizar_texto(current)
    if texto:
        reservas = [
            reserva
            for reserva in reservas
            if texto in normalizar_texto(reserva["nombre_personaje"])
        ]

    return [
        app_commands.Choice(
            name=reserva["nombre_personaje"],
            value=reserva["nombre_personaje"],
        )
        for reserva in reservas[:25]
    ]


def _obtener_similitudes(
    bd: BaseDeDatos, nombre_propuesto: str, obra_asociada: int
) -> dict[str, str] | None:
    if len(nombre_propuesto) <= 3:
        return None

    nombre_propuesto = normalizar_texto(nombre_propuesto)
    reservas = bd.reservas.obtener_reservas_por_obra(id_obra=obra_asociada)
    if not reservas:
        return None
    candidatos = {
        reserva["nombre_normalizado"]: reserva["id_propietario"] for reserva in reservas
    }

    coincidencia = process.extract(
        nombre_propuesto,
        candidatos.keys(),
        scorer=fuzz.WRatio,
        score_cutoff=75,
        limit=1,
    )
    if coincidencia:
        nombre = coincidencia[0][0]
        autor = candidatos[nombre]
        return {"nombre": nombre, "autor": autor}

    return None


def _calcular_expiracion(bd: BaseDeDatos, id_usuario: int) -> date:
    usuario = bd.usuarios.obtener_usuario_por_id(id_usuario=id_usuario)
    if not usuario:
        raise RuntimeError(
            f"El usuario con id {id_usuario} no se encuentra registrado."
        )
    duracion = usuario["duracion_reserva"]
    expiracion = fecha_fin(dias=duracion)

    return expiracion


async def servicio_reservas_crear(
    bot: OkoBot,
    nombre_obra: str,
    nombre_pj: str,
    imagen: Attachment,
    autor: User | Member,
) -> ResultadoServicioCrearReserva:

    if imagen.content_type is None or not imagen.content_type.startswith("image/"):
        return ResultadoServicioCrearReserva(
            estado=EstadoServicioReservaCrear.ERROR_NOT_IMAGE, solicitud=None
        )

    usuario = bot.bd.usuarios.obtener_usuario_por_id(id_usuario=autor.id)
    if usuario:
        reservas = bot.bd.reservas.obtener_reservas_activas_por_usuario(
            id_propietario=autor.id
        )
        fichas = bot.bd.fichas.obtener_fichas_por_usuario(id_propietario=autor.id)
        if len(fichas) == usuario["max_fichas"]:
            return ResultadoServicioCrearReserva(
                estado=EstadoServicioReservaCrear.ERROR_ALL_RECORDS, solicitud=None
            )
        if (len(reservas) + len(fichas) >= usuario["max_fichas"]) or len(
            reservas
        ) >= usuario["max_reservas"]:
            return ResultadoServicioCrearReserva(
                estado=EstadoServicioReservaCrear.ERROR_NO_SLOTS, solicitud=None
            )
    else:
        raise RuntimeError(f"El usuario {autor.id} no está registrado.")

    obra = bot.bd.obras.obtener_obra_por_nombre_normalizado(nombre_obra=nombre_obra)

    if not obra:
        return ResultadoServicioCrearReserva(
            estado=EstadoServicioReservaCrear.ERROR_NOT_FOUND, solicitud=None
        )
    duplicado = bot.bd.reservas.obtener_reservas_por_nombre_normalizado(
        nombre=nombre_pj
    )
    if duplicado:
        return ResultadoServicioCrearReserva(
            estado=EstadoServicioReservaCrear.ERROR_REPEATED, solicitud=None
        )

    candidato = _obtener_similitudes(
        bd=bot.bd, nombre_propuesto=nombre_pj, obra_asociada=obra["id_obra"]
    )

    solicitud = SolicitudReserva(
        id_usuario=autor.id,
        nombre_personaje=nombre_pj,
        id_obra=obra["id_obra"],
        nombre_obra=obra["nombre_obra"],
        imagen=imagen,
        id_canal_esperado=obra["id_hilo"],
        autor_nombre=autor.display_name,
        autor_icono_url=autor.display_avatar.url if autor.display_avatar else None,
        fecha_reserva=obtener_fecha_cdmx().date(),
        fecha_expiracion=_calcular_expiracion(bd=bot.bd, id_usuario=autor.id),
        nombre_duplicado=candidato["nombre"] if candidato else None,
        autor_duplicado=candidato["autor"] if candidato else None,
    )

    return ResultadoServicioCrearReserva(
        estado=EstadoServicioReservaCrear.SUCCESS
        if not candidato
        else EstadoServicioReservaCrear.WARNING_CHECK,
        solicitud=solicitud,
    )


async def servicio_reservas_crear_confirmar(
    bot: OkoBot,
    reserva: SolicitudReserva,
) -> EjecucionReservaCrear:
    fecha_expiracion = fecha_iso(reserva.fecha_expiracion)

    try:
        canal_imagen = await obtener_canal_mensajes(bot=bot, canal_id=ID_REPOSITORIO)
        if canal_imagen is None:
            bot_logger.error(
                f"No se encontró un canal de mensajes válido para el repositorio de imágenes (ID {ID_REPOSITORIO})."
            )
            return EjecucionReservaCrear(
                estado=EstadoReservaCrearConfirmar.FAILED_BEFORE_DATABASE,
                solicitud=reserva,
            )

        imagen = await reserva.imagen.to_file()
        imagen_repo = await canal_imagen.send(
            content=f"Reserva para {reserva.autor_nombre} (ID: {reserva.id_usuario})",
            file=imagen,
        )
    except HTTPException:
        bot_logger.error("No se pudo enviar la imagen al repositorio.", exc_info=True)
        return EjecucionReservaCrear(
            estado=EstadoReservaCrearConfirmar.FAILED_BEFORE_DATABASE,
            solicitud=reserva,
        )

    if not imagen_repo.attachments:
        bot_logger.error(
            f"Discord no devolvió el adjunto subido para la reserva de {reserva.nombre_personaje}."
        )
        return EjecucionReservaCrear(
            estado=EstadoReservaCrearConfirmar.FAILED_BEFORE_DATABASE,
            solicitud=reserva,
        )

    imagen_url = imagen_repo.attachments[0].url

    try:
        id_reserva = bot.bd.reservas.crear_reserva(
            id_propietario=reserva.id_usuario,
            nombre_personaje=reserva.nombre_personaje,
            id_obra=reserva.id_obra,
            fecha_expiracion=fecha_expiracion,
            enlace_imagen=imagen_url,
            id_hilo=reserva.id_canal_esperado,
        )
    except IntegrityError as e:
        if e.sqlite_errorcode == SQLITE_CONSTRAINT_UNIQUE:
            bot_logger.info(
                f"La creación de la reserva de {reserva.nombre_personaje} perdió una carrera por unicidad."
            )
            return EjecucionReservaCrear(
                estado=EstadoReservaCrearConfirmar.DUPLICATE,
                solicitud=reserva,
            )
        else:
            raise

    try:
        datos_reserva = await obtener_datos_reserva(bot=bot, id_reserva=id_reserva)
    except HTTPException:
        bot_logger.error(
            f"No se pudieron recuperar los datos de la reserva {id_reserva} después de guardarla.",
            exc_info=True,
        )
        return EjecucionReservaCrear(
            estado=EstadoReservaCrearConfirmar.PENDING_DISCORD_SYNC,
            solicitud=reserva,
            id_reserva=id_reserva,
        )

    if datos_reserva is None:
        bot_logger.error(
            f"No se encontraron los datos de la reserva {id_reserva} después de guardarla."
        )
        return EjecucionReservaCrear(
            estado=EstadoReservaCrearConfirmar.PENDING_DISCORD_SYNC,
            solicitud=reserva,
            id_reserva=id_reserva,
        )

    try:
        canal_reserva = await obtener_canal_mensajes(
            bot=bot, canal_id=reserva.id_canal_esperado
        )
    except HTTPException:
        bot_logger.error(
            f"No se pudo consultar el canal de destino de la reserva {id_reserva}.",
            exc_info=True,
        )
        return EjecucionReservaCrear(
            estado=EstadoReservaCrearConfirmar.PENDING_DISCORD_SYNC,
            solicitud=reserva,
            id_reserva=id_reserva,
        )

    if canal_reserva is None:
        bot_logger.error(
            f"No se encontró un canal de mensajes válido (ID {reserva.id_canal_esperado}) para la reserva {id_reserva}."
        )
        return EjecucionReservaCrear(
            estado=EstadoReservaCrearConfirmar.PENDING_DISCORD_SYNC,
            solicitud=reserva,
            id_reserva=id_reserva,
        )

    try:
        mensaje = await canal_reserva.send(embed=embed_reserva(reserva=datos_reserva))
    except HTTPException:
        bot_logger.error(
            f"No se pudo publicar la reserva {id_reserva} en el canal {reserva.id_canal_esperado}.",
            exc_info=True,
        )
        return EjecucionReservaCrear(
            estado=EstadoReservaCrearConfirmar.PENDING_DISCORD_SYNC,
            solicitud=reserva,
            id_reserva=id_reserva,
        )

    try:
        sincronizada = bot.bd.reservas.actualizar_mensaje_y_sincronizacion_reserva(
            id_reserva=id_reserva, nuevo_id_mensaje=mensaje.id
        )
    except Error:
        bot_logger.error(
            f"No se pudo vincular el mensaje {mensaje.id} con la reserva {id_reserva}.",
            exc_info=True,
        )
        await _eliminar_mensaje_no_vinculado(mensaje=mensaje, id_reserva=id_reserva)
        return EjecucionReservaCrear(
            estado=EstadoReservaCrearConfirmar.PENDING_DISCORD_SYNC,
            solicitud=reserva,
            id_reserva=id_reserva,
            id_mensaje=mensaje.id,
        )

    if not sincronizada:
        bot_logger.error(
            f"No se pudo guardar la sincronización del mensaje {mensaje.id} para la reserva {id_reserva}."
        )
        await _eliminar_mensaje_no_vinculado(mensaje=mensaje, id_reserva=id_reserva)
        return EjecucionReservaCrear(
            estado=EstadoReservaCrearConfirmar.PENDING_DISCORD_SYNC,
            solicitud=reserva,
            id_reserva=id_reserva,
            id_mensaje=mensaje.id,
        )

    audit_logger.info(
        f"Reserva {reserva.nombre_personaje} - ID {id_reserva} para la obra {reserva.nombre_obra} creada por {datos_reserva.autor_nombre} (ID {reserva.id_usuario})."
    )

    try:
        actividad_actualizada = bot.bd.usuarios.actualizar_actividad(
            id_usuario=reserva.id_usuario
        )
    except Error:
        bot_logger.error(
            f"La reserva {id_reserva} se creó, pero no se pudo actualizar la actividad del usuario {reserva.id_usuario}.",
            exc_info=True,
        )
    else:
        if actividad_actualizada:
            audit_logger.info(
                f"Actividad actualizada para el usuario {reserva.id_usuario} tras crear la reserva {id_reserva}."
            )
        else:
            bot_logger.warning(
                f"La reserva {id_reserva} se creó, pero no se encontró al usuario {reserva.id_usuario} para actualizar su actividad."
            )

    return EjecucionReservaCrear(
        estado=EstadoReservaCrearConfirmar.CONFIRMED,
        solicitud=reserva,
        id_reserva=id_reserva,
        id_mensaje=mensaje.id,
    )


async def servicio_log_reserva_creada(
    bot: OkoBot, resultado: EjecucionReservaCrear, autor: User | Member
) -> None:
    if resultado.estado is not EstadoReservaCrearConfirmar.CONFIRMED:
        raise ValueError("El log requiere una reserva creada correctamente.")

    try:
        canal = await obtener_canal_mensajes(bot=bot, canal_id=ID_LOGS_RESERVAS)
        if canal is None:
            bot_logger.warning(
                f"No se encontró el canal de logs de reservas con ID {ID_LOGS_RESERVAS}."
            )
            return

        await canal.send(
            content="Reserva creada.",
            embed=embed_reserva_crear_log(resultado=resultado, autor=autor),
        )
    except HTTPException:
        bot_logger.error(
            f"No se pudo enviar el log de creación para la reserva "
            f"{resultado.id_reserva}.",
            exc_info=True,
        )


async def _eliminar_mensaje_no_vinculado(mensaje: Message, id_reserva: int) -> bool:
    try:
        await mensaje.delete()
    except HTTPException:
        bot_logger.error(
            f"No se pudo eliminar el mensaje {mensaje.id} publicado sin vincular a la reserva {id_reserva}.",
            exc_info=True,
        )
        return False
    else:
        bot_logger.info(
            f"Se eliminó el mensaje {mensaje.id} porque no pudo vincularse con la reserva {id_reserva}."
        )
        return True


async def servicio_reservas_mover(
    bot: OkoBot,
    reserva_nombre: str,
    obra_destino_nombre: str,
) -> EjecucionReservaMover:
    id_obra_default = _obtener_obra_default(bot.bd)["id_obra"]
    reserva_db = bot.bd.reservas.obtener_reserva_por_nombre_y_obra(
        nombre=reserva_nombre,
        id_obra=id_obra_default,
    )
    if reserva_db is None:
        return EjecucionReservaMover(
            estado=EstadoEjecucionReservaMover.RESERVATION_NOT_FOUND
        )

    reserva = await obtener_datos_reserva(bot=bot, id_reserva=reserva_db["id_reserva"])
    if reserva is None:
        raise RuntimeError(
            f"No se pudieron recuperar los datos de la reserva "
            f"{reserva_db['id_reserva']} para trasladarla."
        )

    origen = {
        "reserva": reserva,
        "nombre_obra_origen": reserva.nombre_obra,
        "id_hilo_origen": reserva.id_hilo,
        "id_mensaje_origen": reserva.id_mensaje,
    }
    obra_destino = bot.bd.buscar_obra_por_nombre_o_alias(obra_destino_nombre)
    if (
        obra_destino is None
        or obra_destino["id_obra"] == id_obra_default
        or obra_destino["id_obra"] == reserva.id_obra
        or obra_destino["id_hilo"] == reserva.id_hilo
    ):
        return EjecucionReservaMover(
            estado=EstadoEjecucionReservaMover.INVALID_DESTINATION,
            nombre_obra_destino=obra_destino_nombre,
            **origen,
        )

    id_hilo_destino = obra_destino["id_hilo"]
    try:
        canal_destino = await obtener_canal_mensajes(bot=bot, canal_id=id_hilo_destino)
    except HTTPException:
        bot_logger.error(
            f"No se pudo consultar el canal destino {id_hilo_destino} para "
            f"trasladar la reserva {reserva.id_reserva}.",
            exc_info=True,
        )
        return EjecucionReservaMover(
            estado=EstadoEjecucionReservaMover.DESTINATION_UNAVAILABLE,
            nombre_obra_destino=obra_destino["nombre_obra"],
            id_hilo_destino=id_hilo_destino,
            **origen,
        )

    if canal_destino is None:
        bot_logger.warning(
            f"No se encontró el canal destino {id_hilo_destino} para "
            f"trasladar la reserva {reserva.id_reserva}."
        )
        return EjecucionReservaMover(
            estado=EstadoEjecucionReservaMover.DESTINATION_UNAVAILABLE,
            nombre_obra_destino=obra_destino["nombre_obra"],
            id_hilo_destino=id_hilo_destino,
            **origen,
        )

    try:
        mensaje_destino = await canal_destino.send(embed=embed_reserva(reserva=reserva))
    except HTTPException:
        bot_logger.error(
            f"No se pudo publicar la reserva {reserva.id_reserva} en el canal "
            f"destino {id_hilo_destino}.",
            exc_info=True,
        )
        return EjecucionReservaMover(
            estado=EstadoEjecucionReservaMover.POST_FAILED,
            nombre_obra_destino=obra_destino["nombre_obra"],
            id_hilo_destino=id_hilo_destino,
            **origen,
        )

    try:
        actualizada = bot.bd.reservas.mover_reserva_si_sigue_igual(
            id_reserva=reserva.id_reserva,
            id_obra_actual=reserva.id_obra,
            id_hilo_actual=reserva.id_hilo,
            id_mensaje_actual=reserva.id_mensaje,
            estado_actual=reserva.estado,
            fecha_expiracion_actual=reserva.fecha_expiracion.isoformat(),
            id_obra_nueva=obra_destino["id_obra"],
            id_hilo_nuevo=id_hilo_destino,
            id_mensaje_nuevo=mensaje_destino.id,
        )
    except Error:
        db_logger.error(
            f"No se pudo guardar el traslado de la reserva {reserva.id_reserva}.",
            exc_info=True,
        )
        limpieza_completa = await _eliminar_mensaje_no_vinculado(
            mensaje=mensaje_destino, id_reserva=reserva.id_reserva
        )
        return EjecucionReservaMover(
            estado=EstadoEjecucionReservaMover.DATABASE_FAILED,
            nombre_obra_destino=obra_destino["nombre_obra"],
            id_hilo_destino=id_hilo_destino,
            id_mensaje_destino=mensaje_destino.id,
            limpieza_destino_pendiente=not limpieza_completa,
            **origen,
        )

    if not actualizada:
        bot_logger.warning(
            f"La reserva {reserva.id_reserva} cambió durante el traslado; "
            "se eliminó la publicación nueva y se conservó su ubicación actual."
        )
        limpieza_completa = await _eliminar_mensaje_no_vinculado(
            mensaje=mensaje_destino, id_reserva=reserva.id_reserva
        )
        return EjecucionReservaMover(
            estado=EstadoEjecucionReservaMover.RESERVATION_CHANGED,
            nombre_obra_destino=obra_destino["nombre_obra"],
            id_hilo_destino=id_hilo_destino,
            id_mensaje_destino=mensaje_destino.id,
            limpieza_destino_pendiente=not limpieza_completa,
            **origen,
        )

    reserva.id_obra = obra_destino["id_obra"]
    reserva.nombre_obra = obra_destino["nombre_obra"]
    reserva.id_hilo = id_hilo_destino
    reserva.id_mensaje = mensaje_destino.id

    origen_pendiente = False
    if origen["id_mensaje_origen"] is not None:
        try:
            canal_origen = await obtener_canal_mensajes(
                bot=bot, canal_id=origen["id_hilo_origen"]
            )
            if canal_origen is None:
                bot_logger.info(
                    f"El canal original {origen['id_hilo_origen']} ya no existe; "
                    f"no hay un mensaje accesible que eliminar para la reserva "
                    f"{reserva.id_reserva}."
                )
            else:
                mensaje_origen = await obtener_mensaje(
                    canal=canal_origen,
                    mensaje_id=origen["id_mensaje_origen"],
                )
                if mensaje_origen is not None:
                    await mensaje_origen.delete()
        except NotFound:
            pass
        except HTTPException:
            origen_pendiente = True
            bot_logger.error(
                f"No se pudo eliminar el mensaje original de la reserva "
                f"{reserva.id_reserva}; permanece en el canal "
                f"{origen['id_hilo_origen']}.",
                exc_info=True,
            )

    estado = (
        EstadoEjecucionReservaMover.MOVED_WITH_OLD_MESSAGE_PENDING
        if origen_pendiente
        else EstadoEjecucionReservaMover.MOVED
    )
    audit_logger.info(
        f"Reserva {reserva.nombre_personaje} - ID {reserva.id_reserva} trasladada "
        f"de {origen['nombre_obra_origen']} (canal {origen['id_hilo_origen']}) "
        f"a {reserva.nombre_obra} (canal {reserva.id_hilo}). "
        "Motivo: se creó la obra correcta después de registrar la reserva en "
        "Info y solicitudes."
    )
    return EjecucionReservaMover(
        estado=estado,
        nombre_obra_destino=reserva.nombre_obra,
        id_hilo_destino=reserva.id_hilo,
        id_mensaje_destino=mensaje_destino.id,
        **origen,
    )


async def servicio_log_reserva_movida(
    bot: OkoBot, resultado: EjecucionReservaMover, autor: User | Member
) -> None:
    if resultado.estado not in {
        EstadoEjecucionReservaMover.MOVED,
        EstadoEjecucionReservaMover.MOVED_WITH_OLD_MESSAGE_PENDING,
    }:
        raise ValueError("El log requiere un traslado de reserva completado.")

    try:
        canal = await obtener_canal_mensajes(bot=bot, canal_id=ID_LOGS_RESERVAS)
        if canal is None:
            bot_logger.warning(
                f"No se encontró el canal de logs de reservas con ID {ID_LOGS_RESERVAS}."
            )
            return

        await canal.send(
            content="Reserva trasladada a la obra correspondiente.",
            embed=embed_reserva_mover_log(resultado=resultado, autor=autor),
        )
    except HTTPException:
        bot_logger.error(
            f"No se pudo enviar el log del traslado de la reserva "
            f"{resultado.reserva.id_reserva if resultado.reserva else 'desconocida'}.",
            exc_info=True,
        )


async def servicio_reservas_eliminar(
    bot: OkoBot, autor: User | Member, reserva_nombre: str
) -> ResultadoServicioEliminarReserva:

    reservas = bot.bd.reservas.obtener_reservas_cancelables_por_usuario(
        id_propietario=autor.id
    )
    reserva = next(
        (opcion for opcion in reservas if opcion["nombre_personaje"] == reserva_nombre),
        None,
    )
    if reserva is None:
        return ResultadoServicioEliminarReserva(
            estado=EstadoServicioReservaEliminar.ERROR_NOT_OWN, reserva=None
        )

    datos_reserva = await obtener_datos_reserva(
        bot=bot, id_reserva=reserva["id_reserva"]
    )
    if datos_reserva:
        return ResultadoServicioEliminarReserva(
            estado=EstadoServicioReservaEliminar.SUCESS, reserva=datos_reserva
        )
    else:
        raise RuntimeError("No se pudieron recuperar los datos de la reserva.")


async def servicio_reservas_eliminar_confirmar(
    bot: OkoBot,
    reserva: DatosReserva,
    id_solicitante: int,
    *,
    autor_accion: User | Member | None = None,
    motivo: str | None = None,
) -> EjecucionReservaEliminar:
    if id_solicitante != reserva.id_propietario:
        return EjecucionReservaEliminar(
            estado=EstadoEjecucionReservaEliminar.NOT_CANCELLABLE,
            reserva=reserva,
        )

    reserva_db = bot.bd.reservas.cancelar_reserva(
        id_reserva=reserva.id_reserva,
        id_propietario=id_solicitante,
    )
    if reserva_db is None:
        return EjecucionReservaEliminar(
            estado=EstadoEjecucionReservaEliminar.NOT_CANCELLABLE,
            reserva=reserva,
        )

    reserva.estado = EstadoReserva.CANCELADA
    reserva.fecha_estado = timestamp_sqlite_a_cdmx(reserva_db["fecha_estado"]).date()
    reserva.id_mensaje = reserva_db["id_mensaje"]
    nombre_actor = (
        autor_accion.display_name if autor_accion is not None else reserva.autor_nombre
    )
    id_actor = autor_accion.id if autor_accion is not None else id_solicitante
    detalle_motivo = f" Motivo: {motivo}" if motivo else ""
    audit_logger.info(
        f"Reserva {reserva.nombre_personaje} - ID {reserva.id_reserva} para la obra "
        f"{reserva.nombre_obra} cancelada por {nombre_actor} (ID {id_actor})."
        f"{detalle_motivo}"
    )

    if reserva.id_mensaje is None:
        return EjecucionReservaEliminar(
            estado=EstadoEjecucionReservaEliminar.CANCELLED_WITHOUT_MESSAGE,
            reserva=reserva,
        )

    try:
        canal = await obtener_canal_mensajes(bot=bot, canal_id=reserva.id_hilo)
        if canal is None:
            bot_logger.warning(
                f"No se encontró el canal {reserva.id_hilo} para actualizar la reserva {reserva.id_reserva}."
            )
            return EjecucionReservaEliminar(
                estado=EstadoEjecucionReservaEliminar.CANCELLED_PENDING_SYNC,
                reserva=reserva,
            )

        mensaje = await obtener_mensaje(canal=canal, mensaje_id=reserva.id_mensaje)
        if mensaje is None:
            bot_logger.warning(
                f"No se encontró el mensaje {reserva.id_mensaje} de la reserva {reserva.id_reserva}."
            )
            return EjecucionReservaEliminar(
                estado=EstadoEjecucionReservaEliminar.CANCELLED_PENDING_SYNC,
                reserva=reserva,
            )

        await mensaje.edit(embed=embed_reserva(reserva=reserva))
    except HTTPException:
        bot_logger.error(
            f"No se pudo actualizar el mensaje de la reserva {reserva.id_reserva}; la cancelación queda pendiente de sincronización.",
            exc_info=True,
        )
        return EjecucionReservaEliminar(
            estado=EstadoEjecucionReservaEliminar.CANCELLED_PENDING_SYNC,
            reserva=reserva,
        )

    try:
        sincronizada = bot.bd.reservas.actualizar_sincronizacion_reserva(
            id_reserva=reserva.id_reserva,
            nuevo_estado=SincronizacionReserva.SINCRONIZADO,
        )
    except Error:
        bot_logger.error(
            f"El mensaje de la reserva {reserva.id_reserva} se actualizó, pero no se pudo guardar su sincronización.",
            exc_info=True,
        )
        return EjecucionReservaEliminar(
            estado=EstadoEjecucionReservaEliminar.CANCELLED_PENDING_SYNC,
            reserva=reserva,
        )

    if not sincronizada:
        bot_logger.error(
            f"El mensaje de la reserva {reserva.id_reserva} se actualizó, pero no se encontró el registro para marcarlo sincronizado."
        )
        return EjecucionReservaEliminar(
            estado=EstadoEjecucionReservaEliminar.CANCELLED_PENDING_SYNC,
            reserva=reserva,
        )

    return EjecucionReservaEliminar(
        estado=EstadoEjecucionReservaEliminar.CANCELLED_AND_SYNCED,
        reserva=reserva,
    )


async def servicio_reservas_eliminar_veri(
    bot: OkoBot, autor: User | Member, reserva_nombre: str, motivo: str
) -> EjecucionReservaEliminar | None:
    reserva_db = bot.bd.reservas.obtener_reserva_cancelable_por_nombre(
        nombre=reserva_nombre
    )
    if reserva_db is None:
        return None

    reserva = await obtener_datos_reserva(bot=bot, id_reserva=reserva_db["id_reserva"])
    if reserva is None:
        raise RuntimeError(
            f"No se pudieron recuperar los datos de la reserva "
            f"{reserva_db['id_reserva']} para cancelarla."
        )

    return await servicio_reservas_eliminar_confirmar(
        bot=bot,
        reserva=reserva,
        id_solicitante=reserva.id_propietario,
        autor_accion=autor,
        motivo=motivo,
    )


async def servicio_log_reserva_eliminada(
    bot: OkoBot,
    reserva: DatosReserva,
    autor: User | Member | None = None,
    sincronizacion_reintentada: bool = False,
) -> None:
    try:
        canal = await obtener_canal_mensajes(bot=bot, canal_id=ID_LOGS_RESERVAS)
        if canal is None:
            bot_logger.warning(
                f"No se encontró el canal de logs de reservas con ID {ID_LOGS_RESERVAS}."
            )
            return

        await canal.send(
            content=(
                "Sincronización de cancelación completada."
                if sincronizacion_reintentada
                else "Reserva cancelada."
            ),
            embed=embed_reserva_eliminar_log(
                reserva=reserva,
                autor=autor,
                sincronizacion_reintentada=sincronizacion_reintentada,
            ),
        )
    except HTTPException:
        bot_logger.error(
            f"No se pudo enviar el log de cancelación para la reserva {reserva.id_reserva}.",
            exc_info=True,
        )


async def servicio_log_reserva_eliminada_veri(
    bot: OkoBot,
    resultado: EjecucionReservaEliminar,
    autor: User | Member,
    motivo: str,
) -> None:
    if resultado.estado is EstadoEjecucionReservaEliminar.NOT_CANCELLABLE:
        raise ValueError("El log requiere una reserva cancelada.")

    if resultado.estado is EstadoEjecucionReservaEliminar.CANCELLED_AND_SYNCED:
        contenido = "Reserva cancelada por Archivista."
    elif resultado.estado is EstadoEjecucionReservaEliminar.CANCELLED_PENDING_SYNC:
        contenido = "Reserva cancelada por Archivista; sincronización pendiente."
    else:
        contenido = "Reserva cancelada por Archivista; sin mensaje asociado."

    try:
        canal = await obtener_canal_mensajes(bot=bot, canal_id=ID_LOGS_RESERVAS)
        if canal is None:
            bot_logger.warning(
                f"No se encontró el canal de logs de reservas con ID {ID_LOGS_RESERVAS}."
            )
            return

        await canal.send(
            content=contenido,
            embed=embed_reserva_eliminar_veri_log(
                resultado=resultado,
                autor=autor,
                motivo=motivo,
            ),
        )
    except HTTPException:
        bot_logger.error(
            f"No se pudo enviar el log de cancelación por Archivista para la reserva "
            f"{resultado.reserva.id_reserva}.",
            exc_info=True,
        )


async def servicio_log_reserva_renovada(
    bot: OkoBot, resultado: EjecucionReservaRenovar, autor: User | Member
) -> None:
    if (
        resultado.estado is EstadoEjecucionReservaRenovar.NOT_RENEWABLE
        or resultado.reserva is None
    ):
        raise ValueError("El log requiere una reserva renovada.")

    try:
        canal = await obtener_canal_mensajes(bot=bot, canal_id=ID_LOGS_RESERVAS)
        if canal is None:
            bot_logger.warning(
                f"No se encontró el canal de logs de reservas con ID {ID_LOGS_RESERVAS}."
            )
            return

        await canal.send(
            content="Reserva renovada.",
            embed=embed_reserva_renovar_log(resultado=resultado, autor=autor),
        )
    except HTTPException:
        bot_logger.error(
            f"No se pudo enviar el log de renovación de la reserva "
            f"{resultado.reserva.id_reserva}.",
            exc_info=True,
        )


async def servicio_reservas_listar(
    bot: OkoBot, usuario: User | Member
) -> list[DatosReserva]:
    reservas = bot.bd.reservas.obtener_reservas_activas_por_usuario(
        id_propietario=usuario.id
    )
    lista_reservas = []
    for reserva in reservas:
        datos_reserva = await obtener_datos_reserva(
            bot=bot, id_reserva=reserva["id_reserva"]
        )
        if datos_reserva:
            lista_reservas.append(datos_reserva)
    return lista_reservas


async def servicio_reservas_renovar(
    bot: OkoBot, autor: User | Member, reserva_nombre: str
) -> EjecucionReservaRenovar:
    reservas = bot.bd.reservas.obtener_reservas_cancelables_por_usuario(
        id_propietario=autor.id
    )
    reserva_anterior = next(
        (
            reserva
            for reserva in reservas
            if reserva["nombre_personaje"] == reserva_nombre
        ),
        None,
    )
    if reserva_anterior is None:
        return EjecucionReservaRenovar(
            estado=EstadoEjecucionReservaRenovar.NOT_RENEWABLE,
            reserva=None,
        )

    usuario = bot.bd.usuarios.obtener_usuario_por_id(id_usuario=autor.id)
    if usuario is None:
        raise RuntimeError(
            f"No se encontró el perfil del usuario {autor.id} para renovar una reserva."
        )

    nueva_fecha_expiracion = fecha_fin(dias=usuario["duracion_reserva"])
    reserva_actualizada = bot.bd.reservas.renovar_reserva(
        id_reserva=reserva_anterior["id_reserva"],
        id_propietario=autor.id,
        fecha_expiracion=nueva_fecha_expiracion.isoformat(),
    )
    if reserva_actualizada is None:
        return EjecucionReservaRenovar(
            estado=EstadoEjecucionReservaRenovar.NOT_RENEWABLE,
            reserva=None,
        )

    reserva = await obtener_datos_reserva(
        bot=bot, id_reserva=reserva_actualizada["id_reserva"]
    )
    if reserva is None:
        raise RuntimeError(
            f"No se pudieron recuperar los datos de la reserva renovada "
            f"{reserva_actualizada['id_reserva']}."
        )

    if (
        reserva.estado is not EstadoReserva.ACTIVA
        or reserva.fecha_expiracion != nueva_fecha_expiracion
    ):
        return EjecucionReservaRenovar(
            estado=EstadoEjecucionReservaRenovar.NOT_RENEWABLE,
            reserva=None,
        )

    audit_logger.info(
        f"Reserva {reserva.nombre_personaje} - ID {reserva.id_reserva} "
        f"renovada por {autor.display_name} (ID {autor.id}). "
        f"Nueva fecha de expiración: {reserva.fecha_expiracion.isoformat()}."
    )

    if reserva.id_mensaje is None:
        return EjecucionReservaRenovar(
            estado=EstadoEjecucionReservaRenovar.RENEWED_WITHOUT_MESSAGE,
            reserva=reserva,
        )

    try:
        canal = await obtener_canal_mensajes(bot=bot, canal_id=reserva.id_hilo)
        if canal is None:
            bot_logger.warning(
                f"No se encontró el canal {reserva.id_hilo} para actualizar "
                f"la reserva renovada {reserva.id_reserva}."
            )
            return EjecucionReservaRenovar(
                estado=EstadoEjecucionReservaRenovar.RENEWED_PENDING_SYNC,
                reserva=reserva,
            )

        mensaje = await obtener_mensaje(canal=canal, mensaje_id=reserva.id_mensaje)
        if mensaje is None:
            bot_logger.warning(
                f"No se encontró el mensaje {reserva.id_mensaje} de la reserva "
                f"renovada {reserva.id_reserva}."
            )
            return EjecucionReservaRenovar(
                estado=EstadoEjecucionReservaRenovar.RENEWED_PENDING_SYNC,
                reserva=reserva,
            )

        await mensaje.edit(embed=embed_reserva(reserva=reserva))
    except HTTPException:
        bot_logger.error(
            f"No se pudo actualizar el mensaje de la reserva renovada "
            f"{reserva.id_reserva}; la sincronización queda pendiente.",
            exc_info=True,
        )
        return EjecucionReservaRenovar(
            estado=EstadoEjecucionReservaRenovar.RENEWED_PENDING_SYNC,
            reserva=reserva,
        )

    try:
        sincronizada = bot.bd.reservas.marcar_reserva_sincronizada_si_sigue_igual(
            id_reserva=reserva.id_reserva,
            id_mensaje=reserva.id_mensaje,
            estado=EstadoReserva.ACTIVA,
            fecha_expiracion=reserva.fecha_expiracion.isoformat(),
        )
    except Error:
        bot_logger.error(
            f"El mensaje de la reserva {reserva.id_reserva} se actualizó, "
            "pero no se pudo guardar su sincronización.",
            exc_info=True,
        )
        return EjecucionReservaRenovar(
            estado=EstadoEjecucionReservaRenovar.RENEWED_PENDING_SYNC,
            reserva=reserva,
        )

    if not sincronizada:
        bot_logger.error(
            f"La reserva {reserva.id_reserva} cambió mientras se actualizaba su "
            "mensaje; la sincronización queda pendiente."
        )
        try:
            pendiente = bot.bd.reservas.actualizar_sincronizacion_reserva(
                id_reserva=reserva.id_reserva,
                nuevo_estado=SincronizacionReserva.DESINCRONIZADO,
            )
        except Error:
            bot_logger.error(
                f"No se pudo dejar pendiente la sincronización de la reserva "
                f"{reserva.id_reserva}.",
                exc_info=True,
            )
        else:
            if not pendiente:
                bot_logger.error(
                    f"No se encontró la reserva {reserva.id_reserva} para dejar "
                    "pendiente su sincronización."
                )
        return EjecucionReservaRenovar(
            estado=EstadoEjecucionReservaRenovar.RENEWED_PENDING_SYNC,
            reserva=reserva,
        )

    return EjecucionReservaRenovar(
        estado=EstadoEjecucionReservaRenovar.RENEWED_AND_SYNCED,
        reserva=reserva,
    )
