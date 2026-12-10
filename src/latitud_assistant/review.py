# src/latitud_assistant/review.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ HACE ESTE MÓDULO?
# ═══════════════════════════════════════════════════════════════════
# Revisa los eventos de una clase de Latitud con REGLAS FIJAS (sin LLM)
# y devuelve una lista de observaciones (Issue).
#
# ¿Por qué no hacerlo todo con el LLM? Porque estos chequeos (¿la era
# coincide con la fecha?, ¿falta la descripción?) tienen una respuesta
# exacta: con código son gratis, instantáneos y nunca se equivocan. Un
# LLM sería más caro, más lento y a veces erraría.
#
# En la semana 7 el LLM se va a ocupar SOLO de lo que una regla no puede
# ver (posibles errores de contenido, claridad, temas faltantes), y va a
# recibir estas observaciones como contexto. Esa división "reglas para
# lo exacto, LLM para lo ambiguo" es una buena historia de entrevista.
# ═══════════════════════════════════════════════════════════════════

"""Revisión de una clase de Latitud con reglas fijas."""

# ─────────────────────────────────────────────────────────────────────────────
# IMPORTS
# ─────────────────────────────────────────────────────────────────────────────
# Orden convencional (PEP 8): 1) biblioteca estándar, 2) paquetes de
# terceros, 3) nuestro propio código. Cada grupo separado por una línea.
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

# Imports ABSOLUTOS de nuestro paquete: funcionan porque el paquete está
# instalado con `pip install -e .` (ver __init__.py).
from latitud_assistant.dates import parse_year
from latitud_assistant.eras import ERAS_BY_ID, era_for_year
from latitud_assistant.models import Event


# ─────────────────────────────────────────────────────────────────────────────
# TIPOS
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES UN Enum Y POR QUÉ HEREDA DE str?
# ═══════════════════════════════════════════════════════════════════
# Un Enum es un conjunto cerrado de valores con nombre, como un enum de
# Java. Se usa Severity.ERROR en vez del texto "error" suelto, así un
# typo ("eror") se detecta enseguida en vez de pasar en silencio.
#
# HERENCIA: en Python se hereda poniendo las clases padre entre
# paréntesis: class Severity(str, Enum). Se puede heredar de VARIAS
# clases a la vez (herencia múltiple, que Java no permite).
#
# Heredar también de `str` hace que cada valor SEA un string: al
# convertir a JSON sale "error" y no un objeto raro. Lo vamos a
# aprovechar cuando FastAPI devuelva estas observaciones (semana 2).
# ═══════════════════════════════════════════════════════════════════
class Severity(str, Enum):
    ERROR = "error"  # el dato es inconsistente
    WARNING = "warning"  # falta algo importante
    INFO = "info"  # sugerencia de mejora


@dataclass(frozen=True)
class Issue:
    """Una observación sobre un evento."""

    event_id: int
    code: str  # identificador estable para máquinas: "era_mismatch"
    severity: Severity
    message: str  # texto para mostrarle al docente


# ─────────────────────────────────────────────────────────────────────────────
# REVISIÓN DE UN EVENTO
# ─────────────────────────────────────────────────────────────────────────────
def check_event(event: Event) -> list[Issue]:
    """Devuelve las observaciones de un evento (lista vacía si está bien)."""
    # list[Issue] ≈ List<Issue>. [] crea una lista vacía (≈ new ArrayList<>()).
    issues: list[Issue] = []

    # ── Fecha y era ─────────────────────────────────────────────────
    year = parse_year(event.date)

    # if / elif / else: `elif` es la abreviatura de "else if".
    if year is None:
        # .append() agrega al final de la lista (≈ list.add()).
        issues.append(
            Issue(
                event.id,
                "date_unparseable",
                Severity.WARNING,
                # ═══════════════════════════════════════════════════
                # ¿QUÉ ES UN f-string?
                # ═══════════════════════════════════════════════════
                # Un string con prefijo f: lo que va entre {} se
                # evalúa y se inserta. f"año {year}" con year=1492
                # → "año 1492". Es el String.format() de Java pero
                # con las variables escritas en su lugar.
                # ═══════════════════════════════════════════════════
                f"No se reconoce un año en la fecha «{event.date}».",
            )
        )
    # `in` sobre un diccionario pregunta si existe la CLAVE
    # (≈ map.containsKey("modern")). Solo comparamos eras si la del evento
    # es válida; si no, la regla de abajo ya la reporta.
    elif event.era in ERAS_BY_ID:
        expected = era_for_year(year)
        if expected.id != event.era:
            issues.append(
                Issue(
                    event.id,
                    "era_mismatch",
                    Severity.ERROR,
                    # Dos strings literales seguidos dentro de paréntesis
                    # se concatenan solos. Sirve para partir un texto
                    # largo en varias líneas sin usar +.
                    f"La fecha {event.date} corresponde a la era "
                    f"{expected.label}, pero el evento está en "
                    f"{ERAS_BY_ID[event.era].label}.",
                )
            )

    # `not in` es la negación de `in`, se lee como en castellano.
    if event.era not in ERAS_BY_ID:
        issues.append(
            Issue(
                event.id,
                "era_unknown",
                Severity.ERROR,
                f"La era «{event.era}» no existe.",
            )
        )

    # ── Contenido ───────────────────────────────────────────────────
    # .strip() quita espacios y saltos de línea de los extremos (≈ trim()).
    # Así una descripción de puros espacios cuenta como vacía.
    if not event.description.strip():
        issues.append(
            Issue(
                event.id,
                "description_missing",
                Severity.WARNING,
                "El evento no tiene descripción.",
            )
        )

    # Truthiness otra vez: cubre tanto None como "".
    if not event.source_url:
        issues.append(
            Issue(
                event.id,
                "source_missing",
                Severity.INFO,
                "Conviene agregar una fuente externa.",
            )
        )

    if not event.image_url:
        issues.append(
            Issue(
                event.id,
                "image_missing",
                Severity.INFO,
                "Conviene agregar una imagen.",
            )
        )

    return issues


# ─────────────────────────────────────────────────────────────────────────────
# REGLAS DEL CONJUNTO
# ─────────────────────────────────────────────────────────────────────────────
# check_event mira UN evento. Saber si un nombre está repetido exige ver
# TODOS los eventos de la clase, por eso esta regla va aparte.


def _normalize_name(name: str) -> str:
    # .strip() saca los espacios de los extremos y .casefold() pasa a
    # minúsculas para comparar (como toLowerCase(), pero contempla más
    # alfabetos). "  revolución de mayo " y "Revolución de Mayo" quedan iguales.
    return name.strip().casefold()


def _check_duplicate_names(events: list[Event]) -> list[Issue]:
    """Marca todos los eventos cuyo nombre se repite dentro de la clase."""
    # ═══════════════════════════════════════════════════════════════
    # ¿QUÉ ES UN Counter?
    # ═══════════════════════════════════════════════════════════════
    # Un diccionario especializado en CONTAR: recorre una colección y
    # guarda cuántas veces aparece cada elemento.
    #
    #   Counter(["mayo", "mayo", "andes"])  →  {"mayo": 2, "andes": 1}
    #
    # En Java: Collectors.groupingBy(x -> x, Collectors.counting())
    # ═══════════════════════════════════════════════════════════════
    counts = Counter(_normalize_name(event.name) for event in events)

    # Segunda pasada: ya sabemos cuántas veces aparece cada nombre, así
    # que el `if` del final deja pasar solo los eventos repetidos. Son dos
    # recorridos simples, O(n), en vez de comparar todos contra todos, O(n²).
    return [
        Issue(
            event.id,
            "duplicate_name",
            Severity.WARNING,
            f"Hay más de un evento llamado «{event.name.strip()}» en la clase.",
        )
        for event in events
        if counts[_normalize_name(event.name)] > 1
    ]


# ─────────────────────────────────────────────────────────────────────────────
# REVISIÓN DE UNA CLASE COMPLETA
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ Iterable[Event] Y NO list[Event]?
# ═══════════════════════════════════════════════════════════════════
# Iterable = "cualquier cosa que se pueda recorrer con un for": lista,
# tupla, generador, el resultado de una consulta... Pedir lo mínimo que
# la función necesita la hace más flexible. Es como recibir
# Iterable<Event> en vez de ArrayList<Event> en Java: programar contra
# la interfaz, no contra la implementación.
#
# En Python esto se apoya en el DUCK TYPING: "si camina como pato y hace
# cuac, es un pato". No importa de qué clase sea el objeto, sino que
# tenga lo que se usa (acá, que se pueda recorrer). No hace falta que
# declare `implements Iterable` como en Java.
# ═══════════════════════════════════════════════════════════════════
def review_class(events: Iterable[Event]) -> list[Issue]:
    """Revisa todos los eventos de una clase y junta las observaciones."""
    # Pasamos a lista porque vamos a recorrer los eventos más de una vez, y
    # un generador se agota en la primera pasada.
    events = list(events)

    # COMPREHENSION CON DOS for: aplana una lista de listas en una sola.
    # Se lee en el mismo orden que dos for anidados:
    #
    #   result = []
    #   for event in events:
    #       for issue in check_event(event):
    #           result.append(issue)
    #
    # En Java: events.stream().flatMap(e -> checkEvent(e).stream()).toList()
    issues = [issue for event in events for issue in check_event(event)]

    # .extend() agrega TODOS los elementos de otra lista (≈ addAll()).
    # .append() agregaría la lista entera como un único elemento.
    issues.extend(_check_duplicate_names(events))
    return issues
