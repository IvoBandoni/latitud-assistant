"""Revisión de una clase con reglas fijas (sin LLM).

Son los chequeos baratos y siempre correctos. Más adelante, el LLM se va a
ocupar solo de lo que una regla no puede ver (posibles errores de contenido,
claridad, temas faltantes) y va a recibir estos resultados como contexto.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from latitud_assistant.dates import parse_year
from latitud_assistant.eras import ERAS_BY_ID, era_for_year
from latitud_assistant.models import Event


# Heredar de str hace que el enum se serialice a JSON como texto ("error"),
# lo que vamos a necesitar cuando FastAPI devuelva estas observaciones.
class Severity(str, Enum):
    ERROR = "error"  # el dato es inconsistente
    WARNING = "warning"  # falta algo importante
    INFO = "info"  # sugerencia de mejora


@dataclass(frozen=True)
class Issue:
    event_id: int
    code: str
    severity: Severity
    message: str


def check_event(event: Event) -> list[Issue]:
    issues: list[Issue] = []

    year = parse_year(event.date)
    if year is None:
        issues.append(
            Issue(event.id, "date_unparseable", Severity.WARNING,
                  f"No se reconoce un año en la fecha «{event.date}».")
        )
    elif event.era in ERAS_BY_ID:
        expected = era_for_year(year)
        if expected.id != event.era:
            # f-strings: interpolación de variables, como String.format().
            issues.append(
                Issue(event.id, "era_mismatch", Severity.ERROR,
                      f"La fecha {event.date} corresponde a la era "
                      f"{expected.label}, pero el evento está en "
                      f"{ERAS_BY_ID[event.era].label}.")
            )

    if event.era not in ERAS_BY_ID:
        issues.append(
            Issue(event.id, "era_unknown", Severity.ERROR,
                  f"La era «{event.era}» no existe.")
        )

    # .strip() quita espacios: una descripción de puros espacios está vacía.
    if not event.description.strip():
        issues.append(
            Issue(event.id, "description_missing", Severity.WARNING,
                  "El evento no tiene descripción.")
        )

    if not event.source_url:
        issues.append(
            Issue(event.id, "source_missing", Severity.INFO,
                  "Conviene agregar una fuente externa.")
        )

    return issues


def review_class(events: Iterable[Event]) -> list[Issue]:
    """Revisa todos los eventos de una clase y junta las observaciones."""
    # Comprehension con dos `for`: aplana la lista de listas.
    return [issue for event in events for issue in check_event(event)]
