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

import pytest
from fastapi.testclient import TestClient

from latitud_assistant.api import app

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
