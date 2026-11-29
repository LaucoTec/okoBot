import discord

from config import OkoBot
from services.reservation_services import (
    SolicitudReserva,
    servicio_reservas_crear_confirmar,
)


class ReservaCrearConfirmarBoton(discord.ui.Button):
    def __init__(self, disabled: bool = False):
        super().__init__(
            style=discord.ButtonStyle.success, label="Confirmar", disabled=disabled
        )

    async def callback(self, interacttion: discord.Interaction):
        await interacttion.response.defer()
        view = self.view
        if not isinstance(view, ReservaCrearVista):
            return
        embed = await servicio_reservas_crear_confirmar(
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
        embed = await servicio_reservas_crear_confirmar()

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
        self.confirmar = ReservaCrearConfirmarBoton()
        self.add_item(self.confirmar)
        self.cancelar = ReservaCrearCancelarBoton()
        self.add_item(self.cancelar)

    def apagar_botones(self):
        self.clear_items()

    async def on_timeout(self) -> None:
        embed = await servicio_reservas_crear_confirmar()
        self.apagar_botones()
        await self.interaction.edit_original_response(embed=embed, view=self)
