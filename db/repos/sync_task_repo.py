import json
import sqlite3 as sql
import time
from typing import Any

from db.queries import AsistenteDeConsultas
from models.sync_task_models import EstadoTareaSyncDiscord, TareaSyncDiscord


class RepoTareasSyncDiscord(AsistenteDeConsultas):
    def crear_tarea(
        self,
        accion: str,
        payload: dict[str, Any],
        clave_deduplicacion: str | None = None,
    ) -> int:
        """Crea una tarea nueva o devuelve la existente para la misma clave."""

        if not accion.strip():
            raise ValueError("La acción de sincronización no puede estar vacía.")
        if clave_deduplicacion is not None and not clave_deduplicacion.strip():
            raise ValueError("La clave de deduplicación no puede estar vacía.")

        ahora = time.time()
        cursor = self.ejecutar(
            """
            INSERT OR IGNORE INTO tareas_sync_discord (
                accion,
                payload_json,
                estado,
                siguiente_intento,
                clave_deduplicacion,
                fecha_creacion,
                fecha_actualizacion
            )
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                accion,
                json.dumps(payload, ensure_ascii=False),
                EstadoTareaSyncDiscord.PENDIENTE.value,
                ahora,
                clave_deduplicacion,
                ahora,
                ahora,
            ),
        )
        if cursor.rowcount == 0 and clave_deduplicacion is not None:
            existente = self.consulta_uno(
                """
                SELECT id_tarea FROM tareas_sync_discord
                WHERE clave_deduplicacion = ?;
                """,
                (clave_deduplicacion,),
            )
            if existente is not None:
                return existente["id_tarea"]
        if cursor.lastrowid is None:
            raise RuntimeError("No se pudo obtener el ID de la tarea de sincronización.")
        return cursor.lastrowid

    def obtener_tarea_por_id(self, id_tarea: int) -> TareaSyncDiscord | None:
        row = self.consulta_uno(
            "SELECT * FROM tareas_sync_discord WHERE id_tarea = ?;",
            (id_tarea,),
        )
        return self._convertir_tarea(row) if row is not None else None

    def obtener_tareas_listas(
        self, ahora: float | None = None, limite: int = 25
    ) -> list[TareaSyncDiscord]:
        if limite < 1:
            raise ValueError("El límite debe ser mayor o igual a uno.")

        if ahora is None:
            ahora = time.time()

        rows = self.consulta_todos(
            """
            SELECT * FROM tareas_sync_discord
            WHERE (estado = ? AND siguiente_intento <= ?)
                OR (estado = ? AND lease_hasta <= ?)
            ORDER BY
                CASE
                    WHEN estado = ? THEN lease_hasta
                    ELSE siguiente_intento
                END,
                id_tarea
            LIMIT ?;
            """,
            (
                EstadoTareaSyncDiscord.PENDIENTE.value,
                ahora,
                EstadoTareaSyncDiscord.PROCESANDO.value,
                ahora,
                EstadoTareaSyncDiscord.PROCESANDO.value,
                limite,
            ),
        )
        return [self._convertir_tarea(row) for row in rows]

    def reclamar_tarea(
        self,
        id_tarea: int,
        duracion_lease: float = 300,
        ahora: float | None = None,
    ) -> TareaSyncDiscord | None:
        if duracion_lease <= 0:
            raise ValueError("La duración del lease debe ser positiva.")
        if ahora is None:
            ahora = time.time()

        cursor = self.ejecutar(
            """
            UPDATE tareas_sync_discord
            SET estado = ?,
                intentos = intentos + 1,
                lease_hasta = ?,
                fecha_actualizacion = ?
            WHERE id_tarea = ?
                AND (
                    (estado = ? AND siguiente_intento <= ?)
                    OR (estado = ? AND lease_hasta <= ?)
                );
            """,
            (
                EstadoTareaSyncDiscord.PROCESANDO.value,
                ahora + duracion_lease,
                ahora,
                id_tarea,
                EstadoTareaSyncDiscord.PENDIENTE.value,
                ahora,
                EstadoTareaSyncDiscord.PROCESANDO.value,
                ahora,
            ),
        )
        if cursor.rowcount == 0:
            return None
        return self.obtener_tarea_por_id(id_tarea)

    def marcar_completada(self, id_tarea: int, ahora: float | None = None) -> bool:
        if ahora is None:
            ahora = time.time()
        cursor = self.ejecutar(
            """
            UPDATE tareas_sync_discord
            SET estado = ?,
                lease_hasta = NULL,
                fecha_completada = ?,
                fecha_actualizacion = ?
            WHERE id_tarea = ? AND estado = ?;
            """,
            (
                EstadoTareaSyncDiscord.COMPLETADA.value,
                ahora,
                ahora,
                id_tarea,
                EstadoTareaSyncDiscord.PROCESANDO.value,
            ),
        )
        return cursor.rowcount > 0

    def programar_reintento(
        self,
        id_tarea: int,
        retraso_segundos: float,
        tipo_error: str,
        codigo_http: int | None,
        mensaje_error: str,
        ahora: float | None = None,
    ) -> bool:
        if retraso_segundos < 0:
            raise ValueError("El retraso del reintento no puede ser negativo.")
        if ahora is None:
            ahora = time.time()

        cursor = self.ejecutar(
            """
            UPDATE tareas_sync_discord
            SET estado = ?,
                siguiente_intento = ?,
                lease_hasta = NULL,
                ultimo_error_tipo = ?,
                ultimo_codigo_http = ?,
                ultimo_error = ?,
                fecha_actualizacion = ?
            WHERE id_tarea = ? AND estado = ?;
            """,
            (
                EstadoTareaSyncDiscord.PENDIENTE.value,
                ahora + retraso_segundos,
                tipo_error,
                codigo_http,
                mensaje_error,
                ahora,
                id_tarea,
                EstadoTareaSyncDiscord.PROCESANDO.value,
            ),
        )
        return cursor.rowcount > 0

    def marcar_requiere_intervencion(
        self,
        id_tarea: int,
        estado: EstadoTareaSyncDiscord,
        tipo_error: str,
        codigo_http: int | None,
        mensaje_error: str,
        ahora: float | None = None,
    ) -> bool:
        if estado not in {
            EstadoTareaSyncDiscord.BLOQUEADA,
            EstadoTareaSyncDiscord.REQUIERE_RECONCILIACION,
        }:
            raise ValueError("El estado requiere ser bloqueada o reconciliación.")
        if ahora is None:
            ahora = time.time()

        cursor = self.ejecutar(
            """
            UPDATE tareas_sync_discord
            SET estado = ?,
                lease_hasta = NULL,
                ultimo_error_tipo = ?,
                ultimo_codigo_http = ?,
                ultimo_error = ?,
                fecha_actualizacion = ?
            WHERE id_tarea = ? AND estado = ?;
            """,
            (
                estado.value,
                tipo_error,
                codigo_http,
                mensaje_error,
                ahora,
                id_tarea,
                EstadoTareaSyncDiscord.PROCESANDO.value,
            ),
        )
        return cursor.rowcount > 0

    def reencolar_tarea(self, id_tarea: int, ahora: float | None = None) -> bool:
        if ahora is None:
            ahora = time.time()
        cursor = self.ejecutar(
            """
            UPDATE tareas_sync_discord
            SET estado = ?,
                intentos = 0,
                siguiente_intento = ?,
                lease_hasta = NULL,
                ultimo_error_tipo = NULL,
                ultimo_codigo_http = NULL,
                ultimo_error = NULL,
                fecha_completada = NULL,
                fecha_actualizacion = ?
            WHERE id_tarea = ? AND estado IN (?, ?);
            """,
            (
                EstadoTareaSyncDiscord.PENDIENTE.value,
                ahora,
                ahora,
                id_tarea,
                EstadoTareaSyncDiscord.BLOQUEADA.value,
                EstadoTareaSyncDiscord.REQUIERE_RECONCILIACION.value,
            ),
        )
        return cursor.rowcount > 0

    @staticmethod
    def _convertir_tarea(row: sql.Row) -> TareaSyncDiscord:
        payload = json.loads(row["payload_json"])
        if not isinstance(payload, dict):
            raise ValueError(
                f"El payload de la tarea {row['id_tarea']} debe ser un objeto JSON."
            )

        return TareaSyncDiscord(
            id_tarea=row["id_tarea"],
            accion=row["accion"],
            payload=payload,
            estado=EstadoTareaSyncDiscord(row["estado"]),
            intentos=row["intentos"],
            siguiente_intento=row["siguiente_intento"],
            lease_hasta=row["lease_hasta"],
            clave_deduplicacion=row["clave_deduplicacion"],
            ultimo_error_tipo=row["ultimo_error_tipo"],
            ultimo_codigo_http=row["ultimo_codigo_http"],
            ultimo_error=row["ultimo_error"],
        )
