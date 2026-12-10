# tests/test_review.py
#
# Prueba la revisión de clases. Cada test parte de un evento VÁLIDO y
# rompe una sola cosa, así queda claro qué regla se está probando.

from latitud_assistant.models import Event
from latitud_assistant.review import Severity, check_event, review_class


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ SON **overrides Y {**a, **b}?
# ═══════════════════════════════════════════════════════════════════
# `**overrides` en la definición de una función junta todos los
# argumentos con nombre que se le pasen en un DICCIONARIO:
#   make_event(era="medieval", id=2)  →  overrides = {"era": "medieval", "id": 2}
#
# `{**base, **overrides}` crea un diccionario nuevo copiando primero
# `base` y después `overrides`; si una clave está en los dos, gana la de
# la derecha. Es una forma de "completar con valores por defecto".
#
# `Event(**diccionario)` hace lo inverso: DESEMPAQUETA el diccionario en
# argumentos con nombre: Event(id=1, name="...", ...).
#
# Es el patrón "Test Data Builder" de Java, pero en tres líneas.
# (Existe también `*args`, con un asterisco, que junta los argumentos
# POSICIONALES en una tupla; ≈ los varargs String... de Java.)
# ═══════════════════════════════════════════════════════════════════
def make_event(**overrides) -> Event:
    """Evento válido por defecto; cada test cambia solo lo que le interesa."""
    # dict(clave=valor, ...) es otra forma de escribir {"clave": valor, ...}.
    base = dict(
        id=1,
        name="Revolución de Mayo",
        date="1810",
        era="modern",
        description="Se forma la Primera Junta en Buenos Aires.",
        source_url="https://es.wikipedia.org/wiki/Revolución_de_Mayo",
        image_url="https://example.com/mayo.jpg"
    )
    return Event(**{**base, **overrides})


def codes(issues) -> set[str]:
    # SET COMPREHENSION (llaves sin "clave: valor"): arma un set con los
    # códigos. Un set no tiene orden ni repetidos, así que comparar sets
    # verifica "estas observaciones y ninguna otra", sin depender del
    # orden en que se agregaron.
    return {issue.code for issue in issues}


# ─────────────────────────────────────────────────────────────────────────────
# check_event
# ─────────────────────────────────────────────────────────────────────────────
def test_evento_completo_no_tiene_observaciones():
    assert check_event(make_event()) == []


def test_era_inconsistente_con_la_fecha_es_error():
    issues = check_event(make_event(era="medieval"))  # 1810 es Moderna
    assert codes(issues) == {"era_mismatch"}
    # `is` también para miembros de un Enum: cada valor existe una sola
    # vez en memoria, así que se compara identidad.
    assert issues[0].severity is Severity.ERROR


def test_fecha_ilegible_es_advertencia():
    issues = check_event(make_event(date="siglo XIX"))
    assert codes(issues) == {"date_unparseable"}
    assert issues[0].severity is Severity.WARNING


def test_era_inexistente():
    # `in` sobre un set: ¿contiene este elemento? (≈ set.contains()).
    assert "era_unknown" in codes(check_event(make_event(era="prehistoric")))


def test_descripcion_en_blanco_cuenta_como_vacia():
    assert "description_missing" in codes(check_event(make_event(description="   ")))


def test_sin_fuente_es_solo_sugerencia():
    issues = check_event(make_event(source_url=None))
    assert codes(issues) == {"source_missing"}
    assert issues[0].severity is Severity.INFO
    
def test_sin_imagen_es_solo_sugerencia():
    issues = check_event(make_event(image_url=None))
    assert codes(issues) == {"image_missing"}
    assert issues[0].severity is Severity.INFO    


# ─────────────────────────────────────────────────────────────────────────────
# review_class
# ─────────────────────────────────────────────────────────────────────────────
def test_review_class_junta_observaciones_de_todos_los_eventos():
    events = [
        make_event(id=1),  # sin problemas
        make_event(id=2, era="ancient"),
        make_event(id=3, description=""),
    ]
    issues = review_class(events)
    # Set de TUPLAS (event_id, code): verifica a la vez QUÉ problema hay
    # y en QUÉ evento. Las tuplas se pueden meter en un set porque son
    # inmutables (las listas no).
    assert {(i.event_id, i.code) for i in issues} == {
        (2, "era_mismatch"),
        (3, "description_missing"),
    }


