"""Conversión de fechas en texto libre ("1492", "480 a.C.") a años comparables.

Port de `parseYear()` de Latitud (ChronosMap/src/utils/dates.js), con una
diferencia a propósito: si el texto no tiene ningún número devuelve None en vez
de 0. El año 0 no existe, y "no sé qué fecha es" no es lo mismo que "año cero";
el revisor de clases necesita distinguirlos para avisar de fechas ilegibles.
"""

import re

# Las regex se compilan una vez a nivel de módulo, como un `static final Pattern`
# en Java. El prefijo r"" (raw string) evita tener que escapar las barras.
_BC_PATTERN = re.compile(r"a\.?\s*c\.?", re.IGNORECASE)
_DIGITS_PATTERN = re.compile(r"\d+")


def parse_year(date_str: str | None) -> int | None:
    """Devuelve el año como entero (negativo si es a.C.) o None si no hay número.

    Toma el último número del texto: "15 de julio de 1789" -> 1789.
    """
    # `not date_str` es True tanto para None como para "": Python trata los
    # valores vacíos como falsos (no hace falta `s == null || s.isEmpty()`).
    if not date_str:
        return None

    numbers = _DIGITS_PATTERN.findall(date_str)
    if not numbers:
        return None

    year = int(numbers[-1])  # índice -1 = último elemento de la lista
    # Operador ternario de Python: `a if cond else b` (en Java: cond ? a : b).
    return -year if _BC_PATTERN.search(date_str) else year
