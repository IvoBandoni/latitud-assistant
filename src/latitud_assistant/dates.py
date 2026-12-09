# src/latitud_assistant/dates.py
#
# Convierte fechas en texto libre ("1492", "480 a.C.") a un año numérico
# comparable. Es el port de `parseYear()` de Latitud
# (ChronosMap/src/utils/dates.js).
#
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES UN DOCSTRING?
# ═══════════════════════════════════════════════════════════════════
# El texto entre triples comillas """...""" que va justo al principio de
# un módulo, una clase o una función es su DOCSTRING. Es el equivalente
# al Javadoc /** ... */, con una diferencia: Python lo guarda en tiempo
# de ejecución. Podés verlo con help(parse_year) o parse_year.__doc__,
# y los editores lo muestran al pasar el mouse.
#
# Los comentarios con # (como este) son solo para quien lee el código;
# Python los descarta.
# ═══════════════════════════════════════════════════════════════════

"""Conversión de fechas en texto libre a años comparables.

Diferencia a propósito con la versión JS de Latitud: si el texto no tiene
ningún número devuelve None en vez de 0. El año 0 no existe, y "no sé qué
fecha es" no es lo mismo que "año cero": el revisor de clases necesita
distinguirlos para avisar de fechas ilegibles.
"""

# ─────────────────────────────────────────────────────────────────────────────
# IMPORTS
# ─────────────────────────────────────────────────────────────────────────────
# `re` es el módulo de expresiones regulares de la biblioteca estándar
# (como java.util.regex). "import re" trae el módulo entero y después se
# usa con prefijo: re.compile(...), re.IGNORECASE.
import re

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES DEL MÓDULO
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ EL GUION BAJO Y LAS MAYÚSCULAS?
# ═══════════════════════════════════════════════════════════════════
# Python NO tiene `private`, `public` ni `final`. Todo se maneja por
# CONVENCIÓN, y la comunidad la respeta:
#
#   NOMBRE_EN_MAYUSCULAS  → constante, no la reasignes   (≈ static final)
#   _empieza_con_guion    → interno del módulo, no lo uses desde afuera
#                           (≈ private; además, `from dates import *`
#                           no lo exporta)
#   nombre_normal         → API pública
#
# Nombres en snake_case (parse_year), no camelCase (parseYear): es la
# convención oficial de Python (PEP 8). Las clases sí van en PascalCase.
# ═══════════════════════════════════════════════════════════════════
#
# re.compile() prepara la regex una sola vez al cargar el módulo, en vez
# de interpretarla en cada llamada (≈ static final Pattern p = Pattern.compile(...)).
#
# El prefijo r"..." es un RAW STRING: las barras invertidas se toman
# literales. Sin la r habría que escribir "a\\.?\\s*c\\.?", como en Java.
#
# Qué detecta: una "a", un punto opcional (\.?), espacios opcionales (\s*),
# una "c" y otro punto opcional → "a.C.", "a. C.", "aC", "AC".
_BC_PATTERN = re.compile(r"a\.?\s*c\.?", re.IGNORECASE)

# \d+ = uno o más dígitos seguidos → encuentra cada número del texto.
_DIGITS_PATTERN = re.compile(r"\d+")


# ─────────────────────────────────────────────────────────────────────────────
# FUNCIÓN PÚBLICA
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ SON LOS TYPE HINTS?  (date_str: str | None) -> int | None
# ═══════════════════════════════════════════════════════════════════
# `def` define una función. Lo que va después de los dos puntos en cada
# parámetro y después de la flecha -> son ANOTACIONES DE TIPO.
#
#   date_str: str | None   → recibe un string o None
#   -> int | None          → devuelve un int o None
#
# `None` es el `null` de Python. `str | None` equivale a Optional<String>
# (en Python viejo se escribía Optional[str]; la barra existe desde 3.10).
#
# ⚠ DIFERENCIA ENORME CON JAVA: Python NO verifica estos tipos al
# ejecutar. Si alguien pasa un número, el programa corre igual (y falla
# más adelante). Los type hints sirven para:
#   - que el editor autocomplete y marque errores,
#   - herramientas como mypy, que chequean tipos sin ejecutar,
#   - Pydantic y FastAPI (semana 2), que SÍ los usan para validar datos.
#
# Los bloques se definen por INDENTACIÓN (4 espacios), no por llaves {}.
# Los dos puntos ":" al final de la línea abren el bloque.
# ═══════════════════════════════════════════════════════════════════
def parse_year(date_str: str | None) -> int | None:
    """Devuelve el año como entero (negativo si es a.C.) o None si no hay número.

    Toma el último número del texto: "15 de julio de 1789" -> 1789.
    """
    # ═══════════════════════════════════════════════════════════════
    # ¿QUÉ ES "TRUTHINESS"?
    # ═══════════════════════════════════════════════════════════════
    # En Python cualquier valor se puede usar como condición. Se
    # consideran FALSOS: None, False, 0, "" (string vacío), [] (lista
    # vacía), {} (diccionario vacío). Todo lo demás es verdadero.
    #
    # Por eso `not date_str` cubre de una sola vez lo que en Java sería
    #   date_str == null || date_str.isEmpty()
    #
    # Los operadores lógicos son palabras: `not`, `and`, `or`
    # (en vez de !, &&, ||).
    # ═══════════════════════════════════════════════════════════════
    if not date_str:
        return None

    # findall() devuelve una LISTA con todos los textos que coinciden.
    # "15 de julio de 1789" → ["15", "1789"]   (¡son strings, no números!)
    # No hace falta declarar el tipo de `numbers`: Python lo infiere
    # (como `var` en Java 10+).
    numbers = _DIGITS_PATTERN.findall(date_str)
    if not numbers:  # lista vacía → falso → no había ningún número
        return None

    # ÍNDICES NEGATIVOS: numbers[-1] es el ÚLTIMO elemento,
    # numbers[-2] el anteúltimo. En Java: list.get(list.size() - 1).
    # int("1789") convierte el texto a entero (≈ Integer.parseInt).
    year = int(numbers[-1])

    # OPERADOR TERNARIO de Python: `valor_si_true if condición else valor_si_false`
    # En Java:  cond ? a : b   → se lee distinto, pero hace lo mismo.
    #
    # .search() busca el patrón en cualquier parte del texto y devuelve
    # un objeto Match (verdadero) o None (falso). Gracias a la
    # truthiness, se puede usar directo como condición.
    return -year if _BC_PATTERN.search(date_str) else year
