import sqlite3 as sql

from db.queries import AsistenteDeConsultas
from models.db_models import SincronizacionReserva
from models.reservation_models import EstadoReserva
from utils.text_utils import normalizar_texto


class RepoReservas(AsistenteDeConsultas):
    def crear_reserva(
        self,
        id_propietario: int,
        nombre_personaje: str,
        id_obra: int,
        fecha_expiracion: str,
        enlace_imagen: str,
        id_hilo: int,
        id_mensaje: int | None = None,
    ) -> int:
        """Crea una nueva reserva en la base de datos."""

        nombre_normalizado = normalizar_texto(nombre_personaje)
        cursor = self.ejecutar(
            """
            INSERT INTO reservas (
                id_propietario, nombre_personaje, nombre_normalizado, id_obra,
                fecha_expiracion, enlace_imagen, id_hilo, id_mensaje, sincronizado
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
            (
                id_propietario,
                nombre_personaje,
                nombre_normalizado,
                id_obra,
                fecha_expiracion,
                enlace_imagen,
                id_hilo,
                id_mensaje,
                SincronizacionReserva.DESINCRONIZADO,
            ),
        )
        id_reserva = cursor.lastrowid
        if id_reserva is None:
            raise RuntimeError("No se pudo obtener el ID de la nueva reserva.")

        return id_reserva

    def obtener_reserva_por_id(self, id_reserva: int) -> sql.Row | None:
        """Obtiene una reserva por su ID."""

        return self.consulta_uno(
            """
            SELECT * FROM reservas WHERE id_reserva = ?;
        """,
            (id_reserva,),
        )

    # TODO: Revisar si es necesaria esta función
    def obtener_reservas(self) -> list[sql.Row]:
        """Obtiene todas las reservas de la base de datos."""

        return self.consulta_todos("""
            SELECT * FROM reservas;
        """)

    def obtener_reserva_por_nombre_normalizado(
        self, nombre: str, id_obra: int
    ) -> sql.Row | None:
        """Obtiene una reserva por nombre normalizado dentro de una obra."""

        nombre_normalizado = normalizar_texto(nombre)
        return self.consulta_uno(
            """
            SELECT * FROM reservas
            WHERE nombre_normalizado = ? AND id_obra = ?
            ORDER BY fecha_reserva DESC;
        """,
            (nombre_normalizado, id_obra),
        )

    # TODO: Verifica si esta función es necesaria
    def obtener_reservas_por_nombre_normalizado(self, nombre: str) -> list[sql.Row]:
        """Obtiene todas las reservas que coinciden con el nombre normalizado, ordenadas por fecha de reserva descendente."""

        nombre_normalizado = normalizar_texto(nombre)
        return self.consulta_todos(
            """
            SELECT * FROM reservas WHERE nombre_normalizado = ? ORDER BY fecha_reserva DESC;
        """,
            (nombre_normalizado,),
        )

    # TODO: Verifica si esta función es necesaria junto a la anterior
    def obtener_reservas_similares_por_nombre_normalizado(
        self, nombre: str
    ) -> list[sql.Row]:
        """Obtiene todas las reservas que contienen el nombre normalizado, ordenadas por fecha de reserva descendente."""

        nombre_normalizado = normalizar_texto(nombre)
        patron = f"%{nombre_normalizado}%"
        return self.consulta_todos(
            """
            SELECT * FROM reservas WHERE nombre_normalizado LIKE ? ORDER BY fecha_reserva DESC;
        """,
            (patron,),
        )

    def obtener_reservas_por_usuario(self, id_propietario: int) -> list[sql.Row]:
        """Obtiene todas las reservas de un usuario específico, ordenadas por fecha de reserva descendente."""

        return self.consulta_todos(
            """
            SELECT * FROM reservas WHERE id_propietario = ? ORDER BY fecha_reserva DESC;
        """,
            (id_propietario,),
        )

    def obtener_reservas_cancelables_por_usuario(
        self, id_propietario: int
    ) -> list[sql.Row]:
        """Obtiene las reservas activas o por expirar que el usuario puede cancelar."""

        return self.consulta_todos(
            """
            SELECT reservas.*, obras.nombre_obra
            FROM reservas
            JOIN obras ON obras.id_obra = reservas.id_obra
            WHERE reservas.id_propietario = ? AND reservas.estado IN (?, ?)
            ORDER BY reservas.fecha_reserva DESC;
            """,
            (
                id_propietario,
                EstadoReserva.ACTIVA.value,
                EstadoReserva.POR_EXPIRAR.value,
            ),
        )

    def obtener_reservas_cancelables(self) -> list[sql.Row]:
        """Obtiene todas las reservas que pueden ser canceladas por un verificador."""

        return self.consulta_todos(
            """
            SELECT reservas.*, obras.nombre_obra
            FROM reservas
            JOIN obras ON obras.id_obra = reservas.id_obra
            WHERE reservas.estado IN (?, ?)
            ORDER BY reservas.fecha_reserva DESC;
            """,
            (EstadoReserva.ACTIVA.value, EstadoReserva.POR_EXPIRAR.value),
        )

    def obtener_reserva_cancelable_por_nombre(
        self, nombre: str, id_obra: int
    ) -> sql.Row | None:
        """Obtiene una reserva cancelable por nombre dentro de una obra."""

        return self.consulta_uno(
            """
            SELECT * FROM reservas
            WHERE nombre_normalizado = ? AND id_obra = ? AND estado IN (?, ?)
            ORDER BY fecha_reserva DESC
            LIMIT 1;
            """,
            (
                normalizar_texto(nombre),
                id_obra,
                EstadoReserva.ACTIVA.value,
                EstadoReserva.POR_EXPIRAR.value,
            ),
        )

    def obtener_reserva_cancelable_por_id(
        self, id_reserva: int
    ) -> sql.Row | None:
        """Obtiene una reserva cancelable por ID."""

        return self.consulta_uno(
            """
            SELECT * FROM reservas
            WHERE id_reserva = ? AND estado IN (?, ?);
            """,
            (
                id_reserva,
                EstadoReserva.ACTIVA.value,
                EstadoReserva.POR_EXPIRAR.value,
            ),
        )

    def obtener_reserva_activa_por_nombre_normalizado(
        self, nombre: str, id_obra: int
    ) -> sql.Row | None:
        """Obtiene una reserva activa, por expirar o congelada por nombre y obra."""

        return self.consulta_uno(
            """
            SELECT * FROM reservas
            WHERE nombre_normalizado = ? AND id_obra = ? AND estado IN (?, ?, ?)
            ORDER BY fecha_reserva DESC
            LIMIT 1;
            """,
            (
                normalizar_texto(nombre),
                id_obra,
                EstadoReserva.ACTIVA.value,
                EstadoReserva.POR_EXPIRAR.value,
                EstadoReserva.CONGELADA.value,
            ),
        )

    def obtener_reservas_por_obra(self, id_obra: int) -> list[sql.Row]:
        """Obtiene todas las reservas de una obra específica, ordenadas por fecha de reserva descendente."""

        return self.consulta_todos(
            """
            SELECT * FROM reservas WHERE id_obra = ? ORDER BY fecha_reserva DESC;
        """,
            (id_obra,),
        )

    def obtener_reservas_activas_por_obra(self, id_obra: int) -> list[sql.Row]:
        """Obtiene las reservas activas, por expirar o congeladas de una obra."""

        return self.consulta_todos(
            """
            SELECT * FROM reservas
            WHERE id_obra = ? AND estado IN (?, ?, ?)
            ORDER BY fecha_reserva DESC;
            """,
            (
                id_obra,
                EstadoReserva.ACTIVA.value,
                EstadoReserva.POR_EXPIRAR.value,
                EstadoReserva.CONGELADA.value,
            ),
        )

    def obtener_reservas_activas_por_usuario(
        self, id_propietario: int
    ) -> list[sql.Row]:
        """Obtiene todas las reservas de un usuario específico que sigan activas, ordenadas por fecha de reserva descendente."""

        return self.consulta_todos(
            """
            SELECT * FROM reservas
            WHERE id_propietario = ? AND estado IN (?, ?, ?)
            ORDER BY fecha_reserva DESC;
        """,
            (
                id_propietario,
                EstadoReserva.ACTIVA.value,
                EstadoReserva.POR_EXPIRAR.value,
                EstadoReserva.CONGELADA.value,
            ),
        )

    # TODO: Revisar si se está usando realmente esta función
    def obtener_reservas_por_expiracion(self, fecha_expiracion: str) -> list[sql.Row]:
        """Obtiene todas las reservas que expiran antes o en la fecha dada, ordenadas por fecha de expiración ascendente."""

        return self.consulta_todos(
            """
            SELECT * FROM reservas WHERE fecha_expiracion <= ? ORDER BY fecha_expiracion ASC;
        """,
            (fecha_expiracion,),
        )

    # TODO: Revisar si se está usando realmente esta función, parece muy específica
    def obtener_reserva_por_nombre_y_obra(
        self, nombre: str, id_obra: int
    ) -> sql.Row | None:
        """Obtiene una reserva por su nombre normalizado y obra. Devuelve la reserva más reciente si hay varias con el mismo nombre y obra."""

        nombre_normalizado = normalizar_texto(nombre)
        return self.consulta_uno(
            """
            SELECT * FROM reservas WHERE nombre_normalizado = ? AND id_obra = ? ORDER BY fecha_reserva DESC;
        """,
            (nombre_normalizado, id_obra),
        )

    def obtener_reservas_pendientes(self) -> list[sql.Row]:
        """Obtiene todas las reservas que no han sido sincronizadas con el sistema externo."""

        return self.consulta_todos(
            """
            SELECT * FROM reservas WHERE sincronizado != 0;
        """
        )

    def renovar_reserva(
        self, id_reserva: int, id_propietario: int, fecha_expiracion: str
    ) -> sql.Row | None:
        """Renueva una reserva elegible del propietario y la deja pendiente de sincronización."""

        cursor = self.ejecutar(
            """
            UPDATE reservas
            SET fecha_reserva = CURRENT_TIMESTAMP,
                fecha_expiracion = ?,
                fecha_estado = CURRENT_TIMESTAMP,
                estado = ?,
                sincronizado = CASE
                    WHEN id_mensaje IS NULL THEN ?
                    ELSE ?
                END
            WHERE id_reserva = ?
                AND id_propietario = ?
                AND estado IN (?, ?);
        """,
            (
                fecha_expiracion,
                EstadoReserva.ACTIVA.value,
                SincronizacionReserva.SIN_ID_MENSAJE,
                SincronizacionReserva.DESINCRONIZADO,
                id_reserva,
                id_propietario,
                EstadoReserva.ACTIVA.value,
                EstadoReserva.POR_EXPIRAR.value,
            ),
        )
        if cursor.rowcount == 0:
            return None

        return self.obtener_reserva_por_id(id_reserva=id_reserva)

    def actualizar_estado_reserva(
        self, id_reserva: int, nuevo_estado: EstadoReserva | str
    ) -> bool:
        """Actualiza el estado y deja pendiente la sincronización del mensaje."""
        try:
            estado = EstadoReserva(nuevo_estado)
        except ValueError as exc:
            estados_validos = ", ".join(estado.value for estado in EstadoReserva)
            raise ValueError(
                f"El estado debe ser uno de: {estados_validos}."
            ) from exc
        if estado is not EstadoReserva.POR_EXPIRAR:
            raise ValueError(
                "Las reservas vencidas o canceladas se eliminan en lugar de persistir su estado."
            )

        cursor = self.ejecutar(
            """
            UPDATE reservas
            SET estado = ?, fecha_estado = CURRENT_TIMESTAMP,
                sincronizado = CASE
                    WHEN id_mensaje IS NULL THEN ?
                    ELSE ?
                END
            WHERE id_reserva = ? AND estado IN (?, ?);
        """,
            (
                estado.value,
                SincronizacionReserva.SIN_ID_MENSAJE,
                SincronizacionReserva.DESINCRONIZADO,
                id_reserva,
                EstadoReserva.ACTIVA.value,
                EstadoReserva.POR_EXPIRAR.value,
            ),
        )

        return cursor.rowcount > 0

    def eliminar_reserva_cancelable(
        self, id_reserva: int, id_propietario: int
    ) -> bool:
        """Elimina una reserva cancelable del propietario."""

        cursor = self.ejecutar(
            """
            DELETE FROM reservas
            WHERE id_reserva = ?
                AND id_propietario = ?
                AND estado IN (?, ?);
            """,
            (
                id_reserva,
                id_propietario,
                EstadoReserva.ACTIVA.value,
                EstadoReserva.POR_EXPIRAR.value,
            ),
        )

        return cursor.rowcount > 0

    def eliminar_reserva_vencida_si_sigue_igual(
        self,
        id_reserva: int,
        estado_actual: EstadoReserva,
        fecha_expiracion: str,
    ) -> bool:
        """Elimina una reserva vencida sólo si no cambió desde su detección."""

        cursor = self.ejecutar(
            """
            DELETE FROM reservas
            WHERE id_reserva = ?
                AND estado = ?
                AND estado IN (?, ?)
                AND fecha_expiracion = ?;
            """,
            (
                id_reserva,
                estado_actual.value,
                EstadoReserva.ACTIVA.value,
                EstadoReserva.POR_EXPIRAR.value,
                fecha_expiracion,
            ),
        )
        return cursor.rowcount > 0

    def eliminar_reservas_activas_por_usuario(self, id_propietario: int) -> int:
        """Elimina las reservas activas del usuario durante su desactivación."""

        cursor = self.ejecutar(
            """
            DELETE FROM reservas
            WHERE id_propietario = ? AND estado IN (?, ?, ?);
            """,
            (
                id_propietario,
                EstadoReserva.ACTIVA.value,
                EstadoReserva.POR_EXPIRAR.value,
                EstadoReserva.CONGELADA.value,
            ),
        )
        return cursor.rowcount

    def actualizar_obra_e_hilo(
        self,
        id_reserva: int,
        nuevo_id_obra: int,
        nuevo_id_hilo: int,
        nuevo_id_mensaje: int,
    ) -> bool:
        """Actualiza el ID de obra, hilo y mensaje asociado a una reserva."""

        cursor = self.ejecutar(
            """
            UPDATE reservas SET id_obra = ?, id_hilo = ?, id_mensaje = ? WHERE id_reserva = ?;
        """,
            (nuevo_id_obra, nuevo_id_hilo, nuevo_id_mensaje, id_reserva),
        )

        return cursor.rowcount > 0

    def mover_reserva_si_sigue_igual(
        self,
        id_reserva: int,
        id_obra_actual: int,
        id_hilo_actual: int,
        id_mensaje_actual: int | None,
        estado_actual: EstadoReserva,
        fecha_expiracion_actual: str,
        id_obra_nueva: int,
        id_hilo_nuevo: int,
        id_mensaje_nuevo: int,
    ) -> bool:
        """Cambia la ubicación sólo si la reserva no cambió durante el traslado."""

        cursor = self.ejecutar(
            """
            UPDATE reservas
            SET id_obra = ?, id_hilo = ?, id_mensaje = ?, sincronizado = ?
            WHERE id_reserva = ?
                AND id_obra = ?
                AND id_hilo = ?
                AND id_mensaje IS ?
                AND estado = ?
                AND fecha_expiracion = ?;
            """,
            (
                id_obra_nueva,
                id_hilo_nuevo,
                id_mensaje_nuevo,
                SincronizacionReserva.SINCRONIZADO,
                id_reserva,
                id_obra_actual,
                id_hilo_actual,
                id_mensaje_actual,
                estado_actual.value,
                fecha_expiracion_actual,
            ),
        )
        return cursor.rowcount > 0

    # TODO: Revisar si es redundante con la función anterior
    def actualizar_mensaje_reserva(
        self, id_reserva: int, nuevo_id_mensaje: int
    ) -> bool:
        """Actualiza el ID del mensaje asociado a una reserva."""

        cursor = self.ejecutar(
            """
            UPDATE reservas SET id_mensaje = ? WHERE id_reserva = ?;
        """,
            (nuevo_id_mensaje, id_reserva),
        )

        return cursor.rowcount > 0

    # TODO: Revisar si es redundante con la función anterior
    def actualizar_obra_id_reserva(self, id_reserva: int, nuevo_id_obra: int) -> bool:
        """Actualiza el ID de obra asociado a una reserva."""

        cursor = self.ejecutar(
            """
            UPDATE reservas SET id_obra = ? WHERE id_reserva = ?;
        """,
            (nuevo_id_obra, id_reserva),
        )

        return cursor.rowcount > 0

    def actualizar_sincronizacion_reserva(
        self, id_reserva: int, nuevo_estado: int
    ) -> bool:
        """Actualiza el estado de sincronización de una reserva."""

        if nuevo_estado not in (0, 1, 2, 3):
            raise ValueError(
                "El estado de sincronización debe ser 0 (sincronizado), 1 (desincronizado), 2 (sin ID de mensaje) o 3 (referencia inválida)."
            )

        cursor = self.ejecutar(
            """
            UPDATE reservas SET sincronizado = ? WHERE id_reserva = ?;
        """,
            (nuevo_estado, id_reserva),
        )

        return cursor.rowcount > 0

    def marcar_reserva_sincronizada_si_sigue_igual(
        self,
        id_reserva: int,
        id_mensaje: int,
        estado: EstadoReserva,
        fecha_expiracion: str,
    ) -> bool:
        """Marca una reserva sincronizada sólo si no cambió mientras se editaba su mensaje."""

        cursor = self.ejecutar(
            """
            UPDATE reservas
            SET sincronizado = ?
            WHERE id_reserva = ?
                AND id_mensaje = ?
                AND estado = ?
                AND fecha_expiracion = ?;
        """,
            (
                SincronizacionReserva.SINCRONIZADO,
                id_reserva,
                id_mensaje,
                estado.value,
                fecha_expiracion,
            ),
        )
        return cursor.rowcount > 0

    def actualizar_mensaje_y_sincronizacion_reserva(
        self, id_reserva: int, nuevo_id_mensaje: int
    ) -> bool:
        """Guarda el mensaje de Discord y marca la reserva sincronizada en una sola operación."""
        cursor = self.ejecutar(
            """
            UPDATE reservas
            SET id_mensaje = ?, sincronizado = ?
            WHERE id_reserva = ?;
        """,
            (
                nuevo_id_mensaje,
                SincronizacionReserva.SINCRONIZADO,
                id_reserva,
            ),
        )
        return cursor.rowcount > 0

    def eliminar_reserva_definitiva(self, id_reserva: int) -> bool:
        """Elimina una reserva de la base de datos. Devuelve True si se eliminó una reserva."""

        cursor = self.ejecutar(
            """
            DELETE FROM reservas WHERE id_reserva = ?;
        """,
            (id_reserva,),
        )

        return cursor.rowcount > 0
