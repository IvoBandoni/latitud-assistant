"""Eras históricas de Latitud (espejo de ChronosMap/src/data/eras.config.js)."""

from dataclasses import dataclass


# @dataclass genera __init__, __repr__ y __eq__ automáticamente, como un
# `record` de Java. frozen=True lo hace inmutable (los campos no se reasignan).
@dataclass(frozen=True)
class Era:
    id: str
    label: str
    start: int | None  # año inicial incluido; None = sin límite inferior
    end: int | None  # año final excluido; None = sin límite superior

    def contains(self, year: int) -> bool:
        after_start = self.start is None or year >= self.start
        before_end = self.end is None or year < self.end
        return after_start and before_end


# Una tupla es una lista inmutable: nadie puede agregar ni sacar eras.
ERAS: tuple[Era, ...] = (
    Era("ancient", "Antigua", None, 500),
    Era("medieval", "Medieval", 500, 1500),
    Era("modern", "Moderna", 1500, 1900),
    Era("contemporary", "Contemporánea", 1900, None),
)

# Dict comprehension: arma un diccionario id -> Era en una línea.
# En Java sería un stream con Collectors.toMap(Era::id, e -> e).
ERAS_BY_ID: dict[str, Era] = {era.id: era for era in ERAS}


def era_for_year(year: int) -> Era:
    """Devuelve la era que contiene ese año. Las eras cubren toda la recta."""
    # next() devuelve el primer elemento que cumple la condición, como
    # stream().filter(...).findFirst().get() en Java.
    return next(era for era in ERAS if era.contains(year))
