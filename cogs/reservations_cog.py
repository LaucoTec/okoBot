from sqlite3 import Error

import discord
from discord import app_commands
from discord.app_commands import CommandOnCooldown, MissingRole
from discord.ext import commands

from config import ID_VERIFICADOR, OkoBot
from embeds.embed_base import generico_error_comando
from embeds.reservation_embeds import (
    embed_reserva_crear,
    embed_reserva_eliminar,
    embed_reserva_eliminar_resultado,
    embed_reserva_mover_resultado,
    embed_reserva_renovar,
)
from logs.loggers import bot_logger, db_logger
from models.reservation_models import (
    EstadoEjecucionReservaEliminar,
    EstadoEjecucionReservaMover,
)
from services.reservation_services import (
    servicio_rerserva_autocompletar_obra,
    servicio_obra_destino_autocompletar,
    servicio_reserva_autocompletar_reserva,
    servicio_reserva_autocompletar_veri,
    servicio_reserva_autocompletar_mover,
    servicio_reservas_crear,
    servicio_reservas_eliminar,
    servicio_reservas_eliminar_veri,
    servicio_reservas_mover,
    servicio_reservas_listar,
    servicio_log_reserva_eliminada_veri,
    servicio_log_reserva_movida,
    servicio_log_reserva_renovada,
    servicio_reservas_renovar,
)
from views.reserva_views import (
    ReservaCrearVista,
    ReservaEliminarVista,
    ReservaListarVista,
)


async def autocompletar_obra(
    interaction: discord.Interaction[OkoBot],
    current: str,
) -> list[app_commands.Choice[str]]:
    bot = interaction.client
    return servicio_rerserva_autocompletar_obra(bd=bot.bd, current=current)


async def autocompletar_reserva(
    interaction: discord.Interaction[OkoBot], current: str
) -> list[app_commands.Choice[str]]:
    bd = interaction.client.bd
    return servicio_reserva_autocompletar_reserva(
        bd=bd, current=current, autor=interaction.user.id
    )


@app_commands.checks.has_role(ID_VERIFICADOR)
async def autocompletar_reserva_veri(
    interaction: discord.Interaction[OkoBot], current: str
) -> list[app_commands.Choice[str]]:
    return servicio_reserva_autocompletar_veri(
        bd=interaction.client.bd, current=current
    )


@app_commands.checks.has_role(ID_VERIFICADOR)
async def autocompletar_reserva_mover(
    interaction: discord.Interaction[OkoBot], current: str
) -> list[app_commands.Choice[str]]:
    return servicio_reserva_autocompletar_mover(
        bd=interaction.client.bd, current=current
    )


@app_commands.checks.has_role(ID_VERIFICADOR)
async def autocompletar_obra_destino(
    interaction: discord.Interaction[OkoBot], current: str
) -> list[app_commands.Choice[str]]:
    return servicio_obra_destino_autocompletar(
        bd=interaction.client.bd, current=current
    )


class ReservaCog(commands.Cog):
    """
    Cog para gestionar las reservas de apariencia en el foro de reservas.
    Permite a los usuarios crear, editar y eliminar reservas, y registra todas las acciones en un canal de logs.
    """

    def __init__(self, bot: OkoBot):
        self.bot = bot

    reservationGroup = app_commands.Group(
        name="reservas", description="Comandos para gestionar reservas de apariencias"
    )

    @reservationGroup.command(
        name="crear", description="Crear una nueva reserva de apariencia"
    )
    @app_commands.describe(
        obra="Obra/Universo de origen del personaje. Si no aparece, elige 'Info y Solicitudes'.",
        nombre="Nombre original del personaje",
        apariencia="Imagen a usar en la reserva del personaje",
    )
    @app_commands.autocomplete(obra=autocompletar_obra)
    @app_commands.checks.cooldown(1, 60.0, key=lambda i: i.user.id)
    async def crear_reserva(
        self,
        interaction: discord.Interaction[OkoBot],
        obra: str,
        nombre: str,
        apariencia: discord.Attachment,
    ):
        interaction.client.bd.usuarios.crear_usuario(id_usuario=interaction.user.id)

        await interaction.response.defer(ephemeral=True)
        resultado = await servicio_reservas_crear(
            bot=interaction.client,
            nombre_obra=obra,
            nombre_pj=nombre,
            imagen=apariencia,
            autor=interaction.user,
        )
        embed = embed_reserva_crear(resultado=resultado)
        if resultado.solicitud:
            view = ReservaCrearVista(
                bot=interaction.client,
                reserva=resultado.solicitud,
                interaction=interaction,
            )

            await interaction.edit_original_response(
                content="Haciendo una reserva", embed=embed, view=view
            )
        else:
            await interaction.edit_original_response(
                content="Haciendo una reserva", embed=embed
            )

    @reservationGroup.command(
        name="eliminar", description="Elimina una nueva reserva de apariencia"
    )
    @app_commands.describe(reserva="Reserva a eliminar")
    @app_commands.autocomplete(reserva=autocompletar_reserva)
    @app_commands.checks.cooldown(1, 60.0, key=lambda i: i.user.id)
    async def eliminar_reserva(
        self, interaction: discord.Interaction[OkoBot], reserva: str
    ):
        await interaction.response.defer(ephemeral=True)
        resultado = await servicio_reservas_eliminar(
            bot=interaction.client, autor=interaction.user, reserva_nombre=reserva
        )
        embed = embed_reserva_eliminar(resultado=resultado)
        if resultado.reserva:
            view = ReservaEliminarVista(
                bot=interaction.client,
                reserva=resultado.reserva,
                interaction=interaction,
            )
            await interaction.edit_original_response(
                content="Eliminando una reserva", embed=embed, view=view
            )
        else:
            await interaction.edit_original_response(
                content="Eliminando una reserva", embed=embed
            )

    @reservationGroup.command(
        name="eliminar_veri",
        description="Cancela una reserva como Archivista",
    )
    @app_commands.describe(
        reserva="Reserva cancelable de cualquier usuario",
        motivo="Motivo de la cancelación",
    )
    @app_commands.autocomplete(reserva=autocompletar_reserva_veri)
    @app_commands.checks.cooldown(1, 60.0, key=lambda interaction: interaction.user.id)
    @app_commands.checks.has_role(ID_VERIFICADOR)
    async def eliminar_reserva_veri(
        self,
        interaction: discord.Interaction[OkoBot],
        reserva: str,
        motivo: app_commands.Range[str, 1, 1000],
    ):
        await interaction.response.defer(ephemeral=True)
        resultado = await servicio_reservas_eliminar_veri(
            bot=interaction.client,
            autor=interaction.user,
            reserva_nombre=reserva,
            motivo=motivo,
        )
        if (
            resultado is not None
            and resultado.estado
            is not EstadoEjecucionReservaEliminar.NOT_CANCELLABLE
        ):
            await servicio_log_reserva_eliminada_veri(
                bot=interaction.client,
                resultado=resultado,
                autor=interaction.user,
                motivo=motivo,
            )
        await interaction.edit_original_response(
            embed=embed_reserva_eliminar_resultado(resultado)
        )

    @reservationGroup.command(
        name="mover",
        description="Mueve una reserva de Info y solicitudes a su obra",
    )
    @app_commands.describe(
        reserva="Reserva ubicada en Info y solicitudes",
        obra_destino="Obra a la que se trasladará la reserva",
    )
    @app_commands.autocomplete(
        reserva=autocompletar_reserva_mover,
        obra_destino=autocompletar_obra_destino,
    )
    @app_commands.checks.cooldown(1, 60.0, key=lambda interaction: interaction.user.id)
    @app_commands.checks.has_role(ID_VERIFICADOR)
    async def mover_reserva(
        self,
        interaction: discord.Interaction[OkoBot],
        reserva: str,
        obra_destino: str,
    ):
        await interaction.response.defer(ephemeral=True)
        resultado = await servicio_reservas_mover(
            bot=interaction.client,
            reserva_nombre=reserva,
            obra_destino_nombre=obra_destino,
        )
        if resultado.estado in {
            EstadoEjecucionReservaMover.MOVED,
            EstadoEjecucionReservaMover.MOVED_WITH_OLD_MESSAGE_PENDING,
        }:
            await servicio_log_reserva_movida(
                bot=interaction.client,
                resultado=resultado,
                autor=interaction.user,
            )
        await interaction.edit_original_response(
            embed=embed_reserva_mover_resultado(resultado)
        )

    @reservationGroup.command(
        name="listar", description="Lista las reservas disponibles de un usuario"
    )
    @app_commands.describe(usuario="Usuario para ver sus reservas")
    async def listar_reservas(
        self,
        interaction: discord.Interaction[OkoBot],
        usuario: discord.User | discord.Member | None = None,
    ):
        if usuario is None:
            usuario = interaction.user

        await interaction.response.send_message(
            view=ReservaListarVista(
                reservas=await servicio_reservas_listar(
                    bot=interaction.client, usuario=usuario
                )
            ),
            ephemeral=True,
        )

    @reservationGroup.command(
        name="renovar", description="Renueva una reserva propia"
    )
    @app_commands.describe(reserva="Reserva propia que deseas renovar")
    @app_commands.autocomplete(reserva=autocompletar_reserva)
    @app_commands.checks.cooldown(
        1, 3 * 24 * 60 * 60, key=lambda interaction: interaction.user.id
    )
    async def renovar_reserva(
        self, interaction: discord.Interaction[OkoBot], reserva: str
    ):
        await interaction.response.defer(ephemeral=True)
        resultado = await servicio_reservas_renovar(
            bot=interaction.client,
            autor=interaction.user,
            reserva_nombre=reserva,
        )
        if resultado.reserva is not None:
            await servicio_log_reserva_renovada(
                bot=interaction.client,
                resultado=resultado,
                autor=interaction.user,
            )
        await interaction.edit_original_response(
            embed=embed_reserva_renovar(resultado)
        )

    async def cog_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ):

        if isinstance(error, CommandOnCooldown):
            tiempo = max(0, int(error.retry_after))
            unidades = (
                (86400, "día", "días"),
                (3600, "hora", "horas"),
                (60, "minuto", "minutos"),
                (1, "segundo", "segundos"),
            )
            partes = []
            for segundos_por_unidad, singular, plural in unidades:
                cantidad, tiempo = divmod(tiempo, segundos_por_unidad)
                if cantidad:
                    partes.append(
                        f"{cantidad} {singular if cantidad == 1 else plural}"
                    )
                if len(partes) == 2:
                    break
            espera = ", ".join(partes) or "menos de un segundo"
            embed = generico_error_comando(
                descripcion=f"Espere ⏱️ {espera} antes de usar este comando nuevamente."
            )
        elif isinstance(error, MissingRole):
            embed = generico_error_comando(
                descripcion="Esta acción esta reservada para nuestros Archivistas. 🔎"
            )
        elif isinstance(error, app_commands.CommandInvokeError):
            embed = generico_error_comando(
                descripcion="Ha surgido un error de nuestro lado, lo intentaremos resolver pronto."
            )
            if isinstance(error.original, Error):
                db_logger.error(
                    f"Error no manejado: {error.original}",
                    exc_info=(
                        type(error.original),
                        error.original,
                        error.original.__traceback__,
                    ),
                )
            else:
                bot_logger.error(
                    f"Error no manejado: {error.original}",
                    exc_info=(
                        type(error.original),
                        error.original,
                        error.original.__traceback__,
                    ),
                )
        else:
            embed = generico_error_comando(
                descripcion="Error desconocido, favor de informar a un administrador."
            )
            bot_logger.error(
                f"Error no manejado: {error}",
                exc_info=(type(error), error, error.__traceback__),
            )
        if not interaction.response.is_done():
            await interaction.response.send_message(
                embed=embed, ephemeral=True, delete_after=20
            )
        else:
            await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(ReservaCog(bot))
