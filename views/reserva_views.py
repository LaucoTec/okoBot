from typing import Any

import discord

from config import OkoBot
from embeds.embed_base import generico_cancelar, generico_error_comando
from embeds.reservation_embeds import (
    embed_reserva_crear_resultado,
    embed_reserva_eliminar_resultado,
)
from logs.loggers import bot_logger
from models.reservation_models import (
    DatosReserva,
    EstadoEjecucionReservaEliminar,
    EstadoReservaCrearConfirmar,
)
from services.reservation_services import (
    SolicitudReserva,
    servicio_log_reserva_creada,
    servicio_log_reserva_eliminada,
    servicio_reservas_crear_confirmar,
    servicio_reservas_eliminar_confirmar,
)
from utils.time_utils import fecha_a_str

COLORES_LISTAR = [
    0x315C9B,
    0x397DB5,
    0x5969B5,
    0x7959AD,
    0x984F9D,
]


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

        if resultado.estado is EstadoReservaCrearConfirmar.CONFIRMED:
            await servicio_log_reserva_creada(
                bot=view.bot, resultado=resultado, autor=interacttion.user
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
        view = self.view
        if not isinstance(view, ReservaEliminarVista):
            await interacttion.response.send_message(
                "No se pudo identificar la confirmación de reserva.", ephemeral=True
            )
            return
        if interacttion.user.id != view.reserva.id_propietario:
            await interacttion.response.send_message(
                "Solo la persona que inició la operación puede confirmar.",
                ephemeral=True,
            )
            return
        if view.procesando:
            await interacttion.response.send_message(
                "La cancelación ya está en proceso.", ephemeral=True
            )
            return

        view.procesando = True
        await interacttion.response.defer()
        resultado = await servicio_reservas_eliminar_confirmar(
            bot=view.bot,
            reserva=view.reserva,
            id_solicitante=interacttion.user.id,
        )

        view.apagar_botones()
        if resultado.estado is not EstadoEjecucionReservaEliminar.NOT_CANCELLABLE:
            await servicio_log_reserva_eliminada(
                bot=view.bot,
                reserva=resultado.reserva,
                autor=interacttion.user,
                sincronizacion_pendiente=(
                    resultado.estado
                    is EstadoEjecucionReservaEliminar.CANCELLED_PENDING_SYNC
                ),
            )
        await interacttion.edit_original_response(
            embed=embed_reserva_eliminar_resultado(resultado), view=None
        )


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
            await interacttion.response.send_message(
                "No se pudo identificar la cancelación de reserva.", ephemeral=True
            )
            return
        if interacttion.user.id != view.reserva.id_propietario:
            await interacttion.response.send_message(
                "Solo la persona que inició la operación puede cancelarla.",
                ephemeral=True,
            )
            return
        if view.procesando:
            await interacttion.response.send_message(
                "La cancelación ya está en proceso.", ephemeral=True
            )
            return
        embed = generico_cancelar(comando="/reserva eliminar")

        view.apagar_botones()
        await interacttion.response.edit_message(embed=embed, view=None)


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
        self.procesando = False
        self.confirmar = ReservaEliminarConfirmarBoton()
        self.add_item(self.confirmar)
        self.cancelar = ReservaEliminarCancelarBoton()
        self.add_item(self.cancelar)

    def apagar_botones(self):
        self.clear_items()
        self.stop()

    async def on_timeout(self) -> None:
        if self.procesando:
            return

        embed = generico_cancelar(comando="/reserva eliminar")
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
            f"Error no manejado en el componente {type(item).__name__} al cancelar una reserva.",
            exc_info=(type(error), error, error.__traceback__),
        )
        embed = generico_error_comando(
            descripcion=(
                "No se pudo completar la cancelación. La reserva podría haberse "
                "cancelado y estar pendiente de sincronización."
            )
        )
        try:
            if interaction.response.is_done():
                await interaction.edit_original_response(embed=embed, view=None)
            else:
                await interaction.response.edit_message(embed=embed, view=None)
        except discord.HTTPException:
            bot_logger.error(
                "No se pudo mostrar el error de cancelación de reserva.",
                exc_info=True,
            )


class ReservaListarVista(discord.ui.LayoutView):
    def __init__(self, reservas: list[DatosReserva]):
        super().__init__(timeout=None)

        if not reservas:
            self.add_item(
                discord.ui.Container(
                    discord.ui.TextDisplay("No hay reservas activas para mostrar."),
                    accent_colour=COLORES_LISTAR[0],
                )
            )
            return

        for indice, reserva in enumerate(reservas):
            detalles = discord.ui.TextDisplay(
                f"## {reserva.nombre_personaje}\n"
                f"**Obra:** {reserva.nombre_obra}\n"
                f"**Expira el:** {fecha_a_str(reserva.fecha_expiracion)}"
            )
            miniatura = discord.ui.Thumbnail(
                reserva.enlace_imagen,
                description=f"Apariencia de {reserva.nombre_personaje}",
            )
            self.add_item(
                discord.ui.Container(
                    discord.ui.Section(detalles, accessory=miniatura),
                    accent_colour=COLORES_LISTAR[indice],
                )
            )
