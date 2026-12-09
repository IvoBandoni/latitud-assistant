import pytest

from latitud_assistant.dates import parse_year


# parametrize es el equivalente a @ParameterizedTest + @CsvSource de JUnit:
# cada tupla corre como un test independiente.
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


@pytest.mark.parametrize("text", [None, "", "siglo XV", "Edad de Bronce"])
def test_parse_year_sin_numero_devuelve_none(text):
    assert parse_year(text) is None
