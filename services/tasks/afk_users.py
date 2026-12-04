from dataclasses import dataclass, field

from config import ID_SERVER, OkoBot
from db import BaseDeDatos
from models.reservation_models import DatosReserva
from utils.discord_utils import obtener_miembro


@dataclass
class UsuarioInactivo:
    id: int
    nombre: str | None
    fichas: dict[int, str]
    reservas: dict[int, str]
    datos_reservas: list[DatosReserva] = field(default_factory=list)
    reservas_sincronizacion_pendiente: list[DatosReserva] = field(
        default_factory=list
    )


@dataclass
class ResultadoUsuariosInactivos:
    usuarios: list[UsuarioInactivo]


def _obtener_registros_inactivos(
    bd: BaseDeDatos, id: int
) -> tuple[dict[int, str], dict[int, str]]:
    fichas_bd = bd.fichas.obtener_fichas_por_usuario_y_estado(
        id_propietario=id, estado="activa"
    )
    fichas = {ficha["id_ficha"]: ficha["nombre_personaje"] for ficha in fichas_bd}

    reservas_bd = bd.reservas.obtener_reservas_activas_por_usuario(id_propietario=id)
    reservas = {
        reserva["id_reserva"]: reserva["nombre_personaje"] for reserva in reservas_bd
    }

    return fichas, reservas


async def obtener_usuarios_inactivos(bot: OkoBot) -> ResultadoUsuariosInactivos:
    usuarios = bot.bd.usuarios.obtener_usuarios_inactivos(dias=5)
    resultado = []
    for usuario in usuarios:
        fichas, reservas = _obtener_registros_inactivos(bot.bd, usuario["id_usuario"])
        if len(fichas) == 0 and len(reservas) == 0:
            continue
        nombre = await obtener_miembro(
            bot=bot, servidor_id=ID_SERVER, usuario_id=usuario["id_usuario"]
        )
        resultado.append(
            UsuarioInactivo(
                id=usuario["id_usuario"],
                nombre=nombre.display_name if nombre is not None else None,
                fichas=fichas,
                reservas=reservas,
            )
        )
    return ResultadoUsuariosInactivos(usuarios=resultado)
