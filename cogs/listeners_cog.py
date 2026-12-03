from sqlite3 import Error

from discord.ext import commands

from config import OkoBot
from logs.loggers import db_logger


class Eventos(commands.Cog):
    """
    Cog para gestionar eventos de Discord, como:
    - Conteo de mensajes para actualizar actividad de usuarios en la base de datos
    """

    def __init__(self, bot: OkoBot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, mensaje):
        if mensaje.author.bot:
            return

        # ---Conteo de mensajes para actualizar actividad---
        idUsuario = mensaje.author.id
        if idUsuario not in self.bot.conteoMensajes:
            self.bot.conteoMensajes[idUsuario] = 1
        if self.bot.conteoMensajes[idUsuario] >= 5:
            try:
                self.bot.bd.usuarios.actualizar_actividad(idUsuario)
                self.bot.conteoMensajes[idUsuario] = 0
            except Error as e:
                db_logger.error(
                    f"Error actualizando actividad para usuario {idUsuario}: {e}",
                    exc_info=True,
                )


async def setup(bot):
    await bot.add_cog(Eventos(bot))
