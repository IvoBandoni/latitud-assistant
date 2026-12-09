from latitud_assistant.models import Event
from latitud_assistant.review import Severity, check_event, review_class


def make_event(**overrides) -> Event:
    """Evento válido por defecto; cada test cambia solo lo que le interesa.

    **overrides recibe argumentos con nombre como un diccionario, y
    {**base, **overrides} mezcla los dos (los de la derecha pisan).
    """
    base = dict(
        id=1,
        name="Revolución de Mayo",
        date="1810",
        era="modern",
        description="Se forma la Primera Junta en Buenos Aires.",
        source_url="https://es.wikipedia.org/wiki/Revolución_de_Mayo",
    )
    return Event(**{**base, **overrides})


def codes(issues) -> set[str]:
    return {issue.code for issue in issues}  # set comprehension


def test_evento_completo_no_tiene_observaciones():
    assert check_event(make_event()) == []


def test_era_inconsistente_con_la_fecha_es_error():
    issues = check_event(make_event(era="medieval"))
    assert codes(issues) == {"era_mismatch"}
    assert issues[0].severity is Severity.ERROR


def test_fecha_ilegible_es_advertencia():
    issues = check_event(make_event(date="siglo XIX"))
    assert codes(issues) == {"date_unparseable"}
    assert issues[0].severity is Severity.WARNING


def test_era_inexistente():
    assert "era_unknown" in codes(check_event(make_event(era="prehistoric")))


def test_descripcion_en_blanco_cuenta_como_vacia():
    assert "description_missing" in codes(check_event(make_event(description="   ")))


def test_sin_fuente_es_solo_sugerencia():
    issues = check_event(make_event(source_url=None))
    assert codes(issues) == {"source_missing"}
    assert issues[0].severity is Severity.INFO


def test_review_class_junta_observaciones_de_todos_los_eventos():
    events = [
        make_event(id=1),
        make_event(id=2, era="ancient"),
        make_event(id=3, description=""),
    ]
    issues = review_class(events)
    assert {(i.event_id, i.code) for i in issues} == {
        (2, "era_mismatch"),
        (3, "description_missing"),
    }
