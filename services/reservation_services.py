from datetime import date
from sqlite3 import SQLITE_CONSTRAINT_UNIQUE, IntegrityError

from discord import Attachment, HTTPException, Member, User, app_commands
from rapidfuzz import fuzz, process

from config import ID_REPOSITORIO, OkoBot
from db.database import BaseDeDatos
from embeds.embed_base import generico_cancelar, generico_error, generico_exito
from embeds.reservation_embeds import embed_reserva
from logs.loggers import audit_logger, bot_logger
from models.db_models import SincronizacionReserva
from models.reservation_models import (
    DatosReserva,
    EstadoReserva,
    EstadoServicioReservaCrear,
    ResultadoServicioCrearReserva,
    SolicitudReserva,
)
from utils.discord_utils import obtener_canal_mensajes, obtener_usuario
from utils.text_utils import normalizar_texto
from utils.time_utils import (
    fecha_fin,
    fecha_iso,
    fecha_iso_a_fecha,
    obtener_fecha_cdmx,
    timestamp_sqlite_a_cdmx,
)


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
        return []

    return [
        app_commands.Choice(name=obra["nombre_obra"], value=obra["nombre_obra"])
        for obra in todasObras[:25]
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
        reservas = bot.bd.reservas.obtener_reservas_por_usuario(id_propietario=autor.id)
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
    bot: OkoBot | None = None,
    reserva: SolicitudReserva | None = None,
):
    if reserva is None or bot is None:
        return generico_cancelar(comando="/reserva crear")

    fecha_expiracion = fecha_iso(reserva.fecha_expiracion)
    try:
        canal_imagen = await obtener_canal_mensajes(bot=bot, canal_id=ID_REPOSITORIO)
        if canal_imagen is None:
            bot_logger.warning(f"No se encontró el canal con ID {ID_REPOSITORIO}")
            raise TypeError(f"No se encontró el canal {ID_REPOSITORIO}")
        else:
            imagen = await reserva.imagen.to_file()
            imagen_repo = await canal_imagen.send(file=imagen)
            imagen_url = imagen_repo.attachments[0].url
    except HTTPException:
        bot_logger.error("No se pudo enviar la imagen al repositorio.", exc_info=True)
        raise

    try:
        idReserva = bot.bd.reservas.crear_reserva(
            id_propietario=reserva.id_usuario,
            nombre_personaje=reserva.nombre_personaje,
            id_obra=reserva.id_obra,
            fecha_expiracion=fecha_expiracion,
            enlace_imagen=imagen_url,
            id_hilo=reserva.id_canal_esperado,
        )
    except IntegrityError as e:
        if e.sqlite_errorcode == SQLITE_CONSTRAINT_UNIQUE:
            return generico_error(
                comando="/reserva crear",
                motivo="Parece que alguien te ganó el personaje mientras confirmabas.",
            )
        else:
            raise

    try:
        datos_reserva = await obtener_datos_reserva(bot=bot, id_reserva=idReserva)
        if datos_reserva:
            embedReserva = embed_reserva(reserva=datos_reserva)
            canal_reserva = await obtener_canal_mensajes(
                bot=bot, canal_id=reserva.id_canal_esperado
            )
            if canal_reserva:
                mensaje = await canal_reserva.send(embed=embedReserva)

                conf1 = bot.bd.reservas.actualizar_mensaje_reserva(
                    id_reserva=idReserva, nuevo_id_mensaje=mensaje.id
                )
                conf2 = bot.bd.reservas.actualizar_sincronizacion_reserva(
                    id_reserva=idReserva,
                    nuevo_estado=SincronizacionReserva.SINCRONIZADO,
                )
                if conf1 and conf2:
                    audit_logger.info(
                        f"Reserva {reserva.nombre_personaje} - ID {idReserva} para la obra {reserva.nombre_obra} creada por {datos_reserva.autor_nombre} (ID {reserva.id_usuario})"
                    )
                    bot.bd.usuarios.actualizar_actividad(id_usuario=reserva.id_usuario)
                    return generico_exito("La reserva ha sido creada exitosamente.")
                else:
                    return generico_error(
                        comando="/reserva crear",
                        motivo="La información no se pudo sincronizar correctamente.",
                    )

    except HTTPException:
        bot_logger.error("No se pudo enviar la reserva al foro.", exc_info=True)
        raise
