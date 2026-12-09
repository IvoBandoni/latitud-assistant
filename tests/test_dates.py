# tests/test_dates.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿CÓMO FUNCIONA pytest?
# ═══════════════════════════════════════════════════════════════════
# pytest busca solo los tests, por convención de nombres:
#   - archivos que empiezan con test_  (test_dates.py)
#   - funciones que empiezan con test_ (test_parse_year_...)
#
# Diferencias con JUnit:
#   - No hace falta una clase ni @Test: una función suelta es un test.
#   - No hay assertEquals, assertTrue, assertNull...: se usa el `assert`
#     nativo de Python. Si falla, pytest muestra los dos valores
#     comparados con detalle (reescribe el assert por dentro).
#
# Se corre con `pytest` desde la raíz del proyecto. Opciones útiles:
#   pytest -v              → muestra cada test por nombre
#   pytest -k era          → solo los tests cuyo nombre contiene "era"
#   pytest tests/test_dates.py → un solo archivo
#
# Los nombres de los tests van en castellano a propósito: describen el
# comportamiento esperado y se leen como una especificación.
# ═══════════════════════════════════════════════════════════════════

# pytest es un paquete de terceros (instalado con pip), no de la
# biblioteca estándar.
import pytest

from latitud_assistant.dates import parse_year


# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES @pytest.mark.parametrize?
# ═══════════════════════════════════════════════════════════════════
# El equivalente a @ParameterizedTest + @CsvSource de JUnit 5. Recibe:
#   1) los nombres de los parámetros: ("text", "expected")
#   2) una lista de TUPLAS, una por caso: ("1492", 1492)
#
# pytest ejecuta la función una vez por tupla, y cada ejecución cuenta
# como un test aparte: si falla uno, los demás igual corren y el reporte
# dice exactamente qué caso falló.
# ═══════════════════════════════════════════════════════════════════
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1492", 1492),
        ("480 a.C.", -480),
        ("44 a. C.", -44),
        ("753 AC", -753),
        ("15 de julio de 1789", 1789),
        ("1914-1918", 1918),  # toma el último número
    ],
)
def test_parse_year_reconoce_formatos(text, expected):
    assert parse_year(text) == expected


# Con un solo parámetro alcanza con una lista de valores sueltos.
@pytest.mark.parametrize("text", [None, "", "siglo XV", "Edad de Bronce"])
def test_parse_year_sin_numero_devuelve_none(text):
    # `is None` y no `== None`: con None siempre se compara identidad.
    assert parse_year(text) is None
