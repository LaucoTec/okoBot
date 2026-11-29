import re

from unidecode import unidecode


def normalizar_texto(texto: str) -> str:
    texto = texto.replace("ꜱ", "s")
    texto = unidecode(texto)
    texto = texto.lower().strip()
    texto = re.sub(r"[^a-z0-9]+", " ", texto)

    return " ".join(texto.split())


def truncar_texto(texto: str, limite: int) -> str:
    if len(texto) <= limite:
        return texto

    return texto[: limite - 3] + "..."
