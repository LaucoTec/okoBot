from typing import Any

import discord

from config import OkoBot
from embeds.embed_base import generico_cancelar, generico_error_comando
from embeds.reservation_embeds import embed_reserva_crear_resultado
from logs.loggers import bot_logger
from models.reservation_models import DatosReserva
from services.reservation_services import (
    SolicitudReserva,
    servicio_reservas_crear_confirmar,
    servicio_reservas_eliminar_confirmar,
)


class ReservaCrearConfirmarBoton(discord.ui.Button):
    def __init__(self, disabled: bool = False):
        super().__init__(
            style=discord.ButtonStyle.success, label="Confirmar", disabled=disabled
        )

    async def callback(self, interacttion: discord.Interaction):
        view = self.view
        if not isinstance(view, ReservaCrearVista):
            raise TypeError("El botón de confirmación no pertenece a su vista.")

        if view.procesando:
            await interacttion.response.send_message(
                "La confirmación ya está en proceso.", ephemeral=True
            )
            return

        view.procesando = True
        await interacttion.response.defer()
        resultado = await servicio_reservas_crear_confirmar(
            bot=view.bot, reserva=view.reserva
        )

        view.apagar_botones()
        await interacttion.edit_original_response(
            embed=embed_reserva_crear_resultado(resultado), view=None
        )


class ReservaEliminarConfirmarBoton(discord.ui.Button):
    def __init__(self, disabled: bool = False):
        super().__init__(
            style=discord.ButtonStyle.success, label="Confirmar", disabled=disabled
        )

    async def callback(self, interacttion: discord.Interaction):
        await interacttion.response.defer()
        view = self.view
        if not isinstance(view, ReservaEliminarVista):
            return
        embed = await servicio_reservas_eliminar_confirmar(
            bot=view.bot, reserva=view.reserva
        )

        view.apagar_botones()
        await interacttion.edit_original_response(embed=embed, view=view)


class ReservaCrearCancelarBoton(discord.ui.Button):
    def __init__(self, disabled: bool = False):
        super().__init__(
            style=discord.ButtonStyle.danger, label="Cancelar", disabled=disabled
        )

    async def callback(self, interacttion: discord.Interaction):
        view = self.view
        if not isinstance(view, ReservaCrearVista):
            return
        embed = generico_cancelar(comando="/reserva crear")

        view.apagar_botones()
        await interacttion.response.edit_message(embed=embed, view=None)


class ReservaEliminarCancelarBoton(discord.ui.Button):
    def __init__(self, disabled: bool = False):
        super().__init__(
            style=discord.ButtonStyle.danger, label="Cancelar", disabled=disabled
        )

    async def callback(self, interacttion: discord.Interaction):
        view = self.view
        if not isinstance(view, ReservaEliminarVista):
            return
        embed = await servicio_reservas_eliminar_confirmar()

        view.apagar_botones()
        await interacttion.response.edit_message(embed=embed, view=view)


class ReservaCrearVista(discord.ui.View):
    def __init__(
        self,
        bot: OkoBot,
        reserva: SolicitudReserva,
        interaction: discord.Interaction,
    ):
        super().__init__(timeout=30)

        self.bot = bot
        self.reserva = reserva
        self.interaction = interaction
        self.procesando = False
        self.confirmar = ReservaCrearConfirmarBoton()
        self.add_item(self.confirmar)
        self.cancelar = ReservaCrearCancelarBoton()
        self.add_item(self.cancelar)

    def apagar_botones(self):
        self.clear_items()
        self.stop()

    async def on_timeout(self) -> None:
        if self.procesando:
            return

        embed = generico_cancelar(comando="/reserva crear")
        self.apagar_botones()
        await self.interaction.edit_original_response(embed=embed, view=None)

    async def on_error(
        self,
        interaction: discord.Interaction,
        error: Exception,
        item: discord.ui.Item[Any],
        /,
    ) -> None:
        self.apagar_botones()
        bot_logger.error(
            f"Error no manejado en el componente {type(item).__name__} al confirmar una reserva.",
            exc_info=(type(error), error, error.__traceback__),
        )
        embed = generico_error_comando(
            descripcion=(
                "No se pudo completar la confirmación. La reserva podría haber "
                "quedado pendiente de sincronización."
            )
        )
        try:
            if interaction.response.is_done():
                await interaction.edit_original_response(embed=embed, view=None)
            else:
                await interaction.response.edit_message(embed=embed, view=None)
        except discord.HTTPException:
            bot_logger.error(
                "No se pudo mostrar el error de confirmación de reserva.",
                exc_info=True,
            )


class ReservaEliminarVista(discord.ui.View):
    def __init__(
        self,
        bot: OkoBot,
        reserva: DatosReserva,
        interaction: discord.Interaction,
    ):
        super().__init__(timeout=30)

        self.bot = bot
        self.reserva = reserva
        self.interaction = interaction
        self.confirmar = ReservaEliminarConfirmarBoton()
        self.add_item(self.confirmar)
        self.cancelar = ReservaEliminarCancelarBoton()
        self.add_item(self.cancelar)

    def apagar_botones(self):
        self.clear_items()

    async def on_timeout(self) -> None:
        embed = await servicio_reservas_eliminar_confirmar()
        self.apagar_botones()
        await self.interaction.edit_original_response(embed=embed, view=self)
