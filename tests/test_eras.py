# tests/test_eras.py
#
# Prueba la búsqueda de era por año, con foco en los LÍMITES entre eras:
# es donde suelen aparecer los errores de "menor" vs "menor o igual".

import pytest

from latitud_assistant.eras import ERAS, era_for_year


@pytest.mark.parametrize(
    ("year", "era_id"),
    [
        (-3000, "ancient"),
        (499, "ancient"),
        (500, "medieval"),  # límite: el año inicial pertenece a la era nueva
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
    # Cada era empieza exactamente donde termina la anterior: no hay
    # huecos ni solapes. Si alguien edita un rango y deja un hueco, este
    # test avisa antes de que era_for_year falle en producción.
    #
    # ═══════════════════════════════════════════════════════════════
    # SLICING Y zip()
    # ═══════════════════════════════════════════════════════════════
    # ERAS[1:] es un SLICE: una copia desde el índice 1 hasta el final
    # (todas menos la primera). Sintaxis general: secuencia[desde:hasta],
    # con `hasta` excluido. ERAS[:2] = las dos primeras.
    #
    # zip(a, b) recorre dos secuencias EN PARALELO y en cada vuelta da
    # una tupla (elemento_de_a, elemento_de_b):
    #   zip(ERAS, ERAS[1:]) → (ancient, medieval), (medieval, modern), ...
    #
    # `for previous, current in ...` DESEMPAQUETA cada tupla en dos
    # variables a la vez (como una destructuring assignment).
    #
    # Si una secuencia es más corta, zip() corta ahí sin avisar. Con
    # strict=True daría error. Acá ERAS[1:] siempre tiene una menos, así
    # que strict=False deja escrito que la diferencia es a propósito.
    # ═══════════════════════════════════════════════════════════════
    for previous, current in zip(ERAS, ERAS[1:], strict=False):
        assert previous.end == current.start
