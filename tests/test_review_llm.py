# tests/test_review_llm.py
#
# Como test_assistant.py: prueba NUESTRO código alrededor de Claude (qué le
# mandamos y qué hacemos con lo que contesta), con el Claude simulado. Si
# Claude encuentra BIEN los errores se mide con evaluaciones, no con tests.

import asyncio
import json

import pytest

from latitud_assistant.claude import AssistantError
from latitud_assistant.models import Event
from latitud_assistant.review import Severity
from latitud_assistant.review_llm import MAX_EVENTS, review_class_llm

MAYO = Event(
    id=1,
    name="Revolución de Mayo",
    date="1810",
    era="modern",
    description="Se forma la Primera Junta, presidida por Cornelio Saavedra.",
    source_url="https://es.wikipedia.org/wiki/Revolución_de_Mayo",
    image_url="https://example.com/mayo.jpg",
)
ANDES = Event(
    id=2,
    name="Cruce de los Andes",
    date="1817",
    era="medieval",  # mal a propósito: lo marca la regla era_mismatch
    description="San Martín cruza la cordillera con el\nEjército de los Andes en 1820.",
    source_url="https://es.wikipedia.org/wiki/Cruce_de_los_Andes",
    image_url="https://example.com/andes.jpg",
)
CLASE = [MAYO, ANDES]


def run_review(fake_claude, events=CLASE, class_name="Independencia"):
    return asyncio.run(review_class_llm(fake_claude.client, events, class_name))


def respond(fake_claude, *issues):
    # Cada issue es (event_id, code, quote); el mensaje no importa acá.
    fake_claude.text = json.dumps(
        {
            "issues": [
                {"event_id": e, "code": c, "quote": q, "message": "Revisalo."}
                for e, c, q in issues
            ]
        }
    )


@pytest.fixture
def fake_claude(fake_claude):
    # Una fixture puede pedir otra con el MISMO nombre: recibe la de
    # conftest.py y la ajusta. Acá, la respuesta por defecto pasa a ser una
    # revisión sin observaciones en vez de una respuesta de /ask.
    respond(fake_claude)
    return fake_claude


# ─────────────────────────────────────────────────────────────────────────────
# EL PEDIDO
# ─────────────────────────────────────────────────────────────────────────────
def test_manda_la_clase_en_el_mensaje_y_no_en_el_system(fake_claude):
    run_review(fake_claude)
    [request] = fake_claude.requests
    [message] = request["messages"]
    assert "<clase>Independencia</clase>" in message["content"]
    assert '<evento id="2" fecha="1817" era="Medieval">' in message["content"]
    assert "Cornelio Saavedra" in message["content"]
    [system] = request["system"]
    assert "Saavedra" not in system["text"]


def test_manda_las_observaciones_de_las_reglas(fake_claude):
    run_review(fake_claude)
    [request] = fake_claude.requests
    content = request["messages"][0]["content"]
    assert "<observaciones_de_reglas>" in content
    assert "- evento 2: La fecha 1817 corresponde a la era" in content


def test_sin_observaciones_de_reglas_lo_dice(fake_claude):
    run_review(fake_claude, events=[MAYO])
    [request] = fake_claude.requests
    assert "(ninguna)" in request["messages"][0]["content"]


def test_esquema_con_codigos_cerrados(fake_claude):
    run_review(fake_claude)
    [request] = fake_claude.requests
    schema = request["output_config"]["format"]["schema"]
    issue = schema["$defs"]["_ClaudeIssue"]
    assert issue["additionalProperties"] is False
    assert set(issue["properties"]["code"]["enum"]) == {
        "possible_factual_error",
        "date_conflict",
        "unclear_description",
        "missing_topic",
    }


def test_piensa_mas_que_ask_y_sin_cache(fake_claude):
    run_review(fake_claude)
    [request] = fake_claude.requests
    assert request["output_config"]["effort"] == "medium"
    assert "cache_control" not in request["system"][0]


# ─────────────────────────────────────────────────────────────────────────────
# LA RESPUESTA
# ─────────────────────────────────────────────────────────────────────────────
def test_devuelve_reglas_y_contenido_con_el_costo(fake_claude):
    respond(fake_claude, (1, "possible_factual_error", "Cornelio Saavedra"))
    review = run_review(fake_claude)
    assert [(i.event_id, i.code) for i in review.issues] == [(2, "era_mismatch")]
    [issue] = review.content_issues
    assert issue.event_id == 1
    assert issue.quote == "Cornelio Saavedra"
    # 1000 × 2 + 200 × 10 por millón, como en test_assistant.py.
    assert review.usage.cost_usd == pytest.approx(0.004)


def test_la_gravedad_la_decide_el_codigo(fake_claude):
    respond(
        fake_claude,
        (2, "date_conflict", "en 1820"),
        (1, "unclear_description", "presidida por"),
        (None, "missing_topic", ""),
    )
    severities = {i.code: i.severity for i in run_review(fake_claude).content_issues}
    assert severities == {
        "date_conflict": Severity.WARNING,
        "unclear_description": Severity.INFO,
        "missing_topic": Severity.INFO,
    }


def test_nunca_es_error(fake_claude):
    respond(fake_claude, (1, "possible_factual_error", "Cornelio Saavedra"))
    [issue] = run_review(fake_claude).content_issues
    assert issue.severity is not Severity.ERROR


def test_cita_ignora_mayusculas_y_saltos_de_linea(fake_claude):
    # En la descripción hay un salto de línea entre "el" y "Ejército".
    respond(fake_claude, (2, "date_conflict", "con el EJÉRCITO de los Andes en 1820"))
    assert len(run_review(fake_claude).content_issues) == 1


@pytest.mark.parametrize(
    "bad",
    [
        (99, "possible_factual_error", "Saavedra"),  # el evento no existe
        (1, "possible_factual_error", "Manuel Belgrano"),  # no está en el texto
        (2, "possible_factual_error", "Cornelio Saavedra"),  # está en OTRO evento
        (1, "unclear_description", ""),  # sin cita
        (None, "date_conflict", "en 1820"),  # sobre un evento, pero sin evento
        (1, "missing_topic", ""),  # sobre la clase, pero con evento
    ],
)
def test_observacion_no_verificable_se_descarta_sin_fallar(fake_claude, bad):
    respond(fake_claude, bad, (2, "date_conflict", "en 1820"))
    review = run_review(fake_claude)
    assert [(i.event_id, i.code) for i in review.content_issues] == [
        (2, "date_conflict")
    ]


def test_falta_un_tema_no_tiene_cita(fake_claude):
    # Aunque Claude mande algo en quote, en missing_topic no se usa.
    respond(fake_claude, (None, "missing_topic", "algo"))
    [issue] = run_review(fake_claude).content_issues
    assert issue.event_id is None
    assert issue.quote is None


def test_observaciones_repetidas(fake_claude):
    respond(
        fake_claude,
        (2, "date_conflict", "en 1820"),
        (2, "date_conflict", "EN 1820 "),
    )
    assert len(run_review(fake_claude).content_issues) == 1


# ─────────────────────────────────────────────────────────────────────────────
# LÍMITES Y ERRORES
# ─────────────────────────────────────────────────────────────────────────────
def test_clase_vacia_no_llama_a_claude(fake_claude):
    with pytest.raises(ValueError):
        run_review(fake_claude, events=[])
    assert fake_claude.requests == []


def test_clase_demasiado_grande_no_llama_a_claude(fake_claude):
    events = [MAYO.model_copy(update={"id": n}) for n in range(MAX_EVENTS + 1)]
    with pytest.raises(ValueError):
        run_review(fake_claude, events=events)
    assert fake_claude.requests == []


def test_error_de_la_api(fake_claude):
    fake_claude.status = 500
    with pytest.raises(AssistantError):
        run_review(fake_claude)


def test_formato_inesperado(fake_claude):
    fake_claude.text = json.dumps({"found": True, "answer": "hola", "sources": []})
    with pytest.raises(AssistantError):
        run_review(fake_claude)
