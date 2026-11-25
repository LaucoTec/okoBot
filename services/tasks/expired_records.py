from dataclasses import dataclass
from datetime import date

from db import BaseDeDatos
from db.repos import RepoFichas, RepoReservas
from utils.time_utils import timestamp_sqlite_a_cdmx


@dataclass
class RegistroAntiguo:
    id_registro: int
    nombre: str
    fecha_estado: date


@dataclass
class ResultadoLimpiezaRegistros:
    fichas_antiguas: list[RegistroAntiguo]
    reservas_antiguas: list[RegistroAntiguo]


def _antiguedad_fichas(repo_fichas: RepoFichas, dias: int) -> list[RegistroAntiguo]:
    datos_fichas = repo_fichas.obtener_fichas_eliminadas_antiguas(dias=dias)
    return [
        RegistroAntiguo(
            id_registro=ficha["id_ficha"],
            nombre=ficha["nombre_personaje"],
            fecha_estado=timestamp_sqlite_a_cdmx(ficha["fecha_estado"]).date(),
        )
        for ficha in datos_fichas
    ]


def _antiguedad_reservas(
    repo_reservas: RepoReservas, dias: int
) -> list[RegistroAntiguo]:
    datos_reservas = repo_reservas.obtener_reservas_vencidas_antiguas(dias=dias)
    return [
        RegistroAntiguo(
            id_registro=reserva["id_reserva"],
            nombre=reserva["nombre_personaje"],
            fecha_estado=timestamp_sqlite_a_cdmx(reserva["fecha_estado"]).date(),
        )
        for reserva in datos_reservas
    ]


def detectar_registros_antiguos(
    bd: BaseDeDatos, dias_tolerancia: int
) -> ResultadoLimpiezaRegistros:

    fichas_antiguas = _antiguedad_fichas(repo_fichas=bd.fichas, dias=dias_tolerancia)
    reservas_antiguas = _antiguedad_reservas(
        repo_reservas=bd.reservas, dias=dias_tolerancia
    )

    return ResultadoLimpiezaRegistros(
        fichas_antiguas=fichas_antiguas,
        reservas_antiguas=reservas_antiguas,
    )
