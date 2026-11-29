from sqlite3 import Error

import discord
from discord import app_commands
from discord.app_commands import CommandOnCooldown, MissingRole
from discord.ext import commands

from config import OkoBot
from embeds.embed_base import generico_error_comando
from embeds.reservation_embeds import embed_reserva_crear_inicial
from logs.loggers import bot_logger, db_logger
from services.reservation_services import (
    servicio_rerserva_autocompletar_obra,
    servicio_reservas_crear,
)
from views.reserva_views import ReservaCrearVista


async def autocompletar_obra(
    interaction: discord.Interaction[OkoBot],
    current: str,
) -> list[app_commands.Choice[str]]:
    bot = interaction.client
    return servicio_rerserva_autocompletar_obra(bd=bot.bd, current=current)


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
        embed = embed_reserva_crear_inicial(resultado=resultado)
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

    async def cog_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ):

        if isinstance(error, CommandOnCooldown):
            tiempo = int(error.retry_after)
            minutos = tiempo // 60
            segundos = tiempo % 60
            embed = generico_error_comando(
                descripcion=f"Espere ⏱️ {minutos} minutos con {segundos} segundos antes de usar este comando nuevamente."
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
