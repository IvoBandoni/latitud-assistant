# tests/test_api.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿CÓMO SE PRUEBA UNA API SIN LEVANTAR EL SERVIDOR?
# ═══════════════════════════════════════════════════════════════════
# TestClient simula los pedidos HTTP en memoria: no abre ningún puerto ni
# hace falta tener uvicorn corriendo. Es el MockMvc de Spring.
#
# Acá NO repetimos las reglas de revisión, que ya están en test_review.py.
# Probamos lo propio de la API: códigos HTTP, forma del JSON y validación.
# ═══════════════════════════════════════════════════════════════════

import json

import pytest
from fastapi.testclient import TestClient

from latitud_assistant.api import app, get_client
from latitud_assistant.auth import DailyQuota, User, current_user, get_quota

client = TestClient(app)

# Un evento con la forma EXACTA que manda la API Go (EventResponse),
# incluidos los campos que nosotros no usamos.
GO_EVENT = {
    "id": 7,
    "name": "Revolución de Mayo",
    "date": "1810",
    "era": "modern",
    "type": "political",
    "description": "Se forma la Primera Junta en Buenos Aires.",
    "coordinates": [-58.37, -34.6],
    "org_id": 1,
    "created_by": 2,
    "class_id": 3,
    "submission_id": None,
    "source_url": "https://example.com/mayo",
    "image_url": "https://example.com/mayo.jpg",
}


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_review_acepta_un_evento_de_la_api_go():
    response = client.post("/review", json={"events": [GO_EVENT]})
    assert response.status_code == 200
    assert response.json() == {"issues": []}


def test_review_devuelve_las_observaciones_como_json():
    # {**GO_EVENT, "era": ...} copia el diccionario cambiando una clave.
    event = {**GO_EVENT, "era": "ancient"}
    response = client.post("/review", json={"events": [event]})

    # Desempaquetar así exige que haya EXACTAMENTE un elemento: si hubiera
    # cero o dos, falla.
    [issue] = response.json()["issues"]
    assert issue["event_id"] == 7
    assert issue["code"] == "era_mismatch"
    # El Enum sale como texto plano porque Severity hereda de str.
    assert issue["severity"] == "error"


@pytest.mark.parametrize(
    "body",
    [
        {},  # falta "events"
        {"events": []},  # ninguno
        {"events": [GO_EVENT] * 501},  # demasiados ([x] * n repite la lista)
        {"events": [{"id": 1}]},  # faltan campos obligatorios
        {"events": [{**GO_EVENT, "id": "hola"}]},  # tipo incorrecto
    ],
)
def test_review_rechaza_datos_invalidos(body):
    # 422 Unprocessable Entity: el JSON se entiende, pero no cumple las reglas.
    assert client.post("/review", json=body).status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# /ask
# ─────────────────────────────────────────────────────────────────────────────
# Una fixture puede pedir otra. Con `yield`, lo de arriba corre ANTES del test
# y lo de abajo DESPUÉS, aunque el test falle (≈ @BeforeEach + @AfterEach).
@pytest.fixture
def claude(fake_claude):
    # Cambia get_client por una función que devuelve el cliente simulado.
    # `lambda: x` es una función sin nombre (≈ () -> x en Java).
    app.dependency_overrides[get_client] = lambda: fake_claude.client
    # Un docente ya logueado, con un cupo nuevo en cada test. El login y el
    # cupo de verdad se prueban en test_auth.py.
    app.dependency_overrides[current_user] = lambda: User(
        id=1, role="teacher", plan="institucional"
    )
    quota = DailyQuota(limit=20)
    app.dependency_overrides[get_quota] = lambda: quota
    yield fake_claude
    app.dependency_overrides.clear()


def test_ask(claude):
    response = client.post("/ask", json={"question": "¿Cómo comparto una clase?"})
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Tocá el botón 🔗."
    assert body["found"] is True
    assert body["sources"] == []
    assert body["cost_usd"] == pytest.approx(0.004)


def test_ask_devuelve_las_citas_como_json(claude):
    claude.text = json.dumps(
        {
            "found": True,
            "answer": "Tocá el +.",
            "sources": [{"video_id": "8B7ncZ3Wa2w", "seconds": 5}],
        }
    )
    response = client.post("/ask", json={"question": "¿Cómo creo un curso?"})
    [source] = response.json()["sources"]
    assert set(source) == {"video_id", "title", "step", "url"}
    assert source["url"] == "https://youtu.be/8B7ncZ3Wa2w?t=5"


@pytest.mark.parametrize("question", ["", "   ", "a" * 501])
def test_ask_rechaza_preguntas_invalidas_sin_gastar(claude, question):
    response = client.post("/ask", json={"question": question})
    assert response.status_code == 422
    assert claude.requests == []  # a Claude no le llegó nada


def test_ask_no_muestra_el_error_interno(claude):
    claude.status = 401
    response = client.post("/ask", json={"question": "¿Cómo creo un curso?"})
    assert response.status_code == 503
    assert "simulado" not in response.text


# `monkeypatch` es una fixture de pytest que cambia algo (acá, una variable de
# entorno) y lo deja como estaba al terminar el test.
def test_ask_sin_clave_configurada(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    get_client.cache_clear()  # por si otro test ya había creado el cliente
    # Un docente logueado, pero el get_client de verdad (sin clave).
    app.dependency_overrides[current_user] = lambda: User(
        id=1, role="teacher", plan="institucional"
    )
    try:
        response = client.post("/ask", json={"question": "¿Cómo creo un curso?"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503


# ─────────────────────────────────────────────────────────────────────────────
# /review/content
# ─────────────────────────────────────────────────────────────────────────────
def test_review_content(claude):
    claude.text = json.dumps(
        {
            "issues": [
                {
                    "event_id": 7,
                    "code": "possible_factual_error",
                    "quote": "en Buenos Aires",
                    "message": "Revisalo.",
                }
            ]
        }
    )
    event = {**GO_EVENT, "era": "ancient"}
    response = client.post(
        "/review/content", json={"events": [event], "class_name": "Mayo"}
    )
    assert response.status_code == 200
    body = response.json()
    assert [i["code"] for i in body["issues"]] == ["era_mismatch"]
    assert body["content_issues"] == [
        {
            "event_id": 7,
            "code": "possible_factual_error",
            "severity": "warning",
            "message": "Revisalo.",
            "quote": "en Buenos Aires",
        }
    ]
    assert body["usage"]["cost_usd"] == pytest.approx(0.004)


def test_review_content_sin_nombre_de_clase(claude):
    claude.text = json.dumps({"issues": []})
    response = client.post("/review/content", json={"events": [GO_EVENT]})
    assert response.status_code == 200
    assert response.json()["content_issues"] == []


@pytest.mark.parametrize(
    "body",
    [
        {"events": []},
        {"events": [GO_EVENT] * 101},  # más que MAX_EVENTS
        {"events": [GO_EVENT], "class_name": "a" * 201},
    ],
)
def test_review_content_rechaza_sin_gastar(claude, body):
    assert client.post("/review/content", json=body).status_code == 422
    assert claude.requests == []


def test_review_content_no_muestra_el_error_interno(claude):
    claude.status = 500
    response = client.post("/review/content", json={"events": [GO_EVENT]})
    assert response.status_code == 503
    assert "simulado" not in response.text
