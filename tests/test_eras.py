import pytest

from latitud_assistant.eras import ERAS, era_for_year


@pytest.mark.parametrize(
    ("year", "era_id"),
    [
        (-3000, "ancient"),
        (499, "ancient"),
        (500, "medieval"),  # límites: el año inicial pertenece a la era nueva
        (1492, "medieval"),
        (1500, "modern"),
        (1810, "modern"),
        (1900, "contemporary"),
        (2026, "contemporary"),
    ],
)
def test_era_for_year(year, era_id):
    assert era_for_year(year).id == era_id


def test_eras_son_contiguas():
    # Cada era empieza donde termina la anterior: no hay huecos ni solapes.
    # zip() recorre dos secuencias en paralelo.
    for previous, current in zip(ERAS, ERAS[1:]):
        assert previous.end == current.start
