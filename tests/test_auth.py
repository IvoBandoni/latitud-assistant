# tests/test_auth.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿CÓMO SE PRUEBA EL LOGIN SIN LA API DE GO?
# ═══════════════════════════════════════════════════════════════════
# Con una API de Latitud simulada (MockTransport, como en
# test_mcp_server.py): tiene una tabla token → usuario y responde a
# GET /api/auth/me igual que la de verdad (handlers/auth.go: Me).
#
# Las rutas se prueban de punta a punta (token → /api/auth/me → plan →
# cupo → Claude simulado). UserCache y DailyQuota se prueban además solas.
# ═══════════════════════════════════════════════════════════════════

from datetime import date

import httpx2
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from latitud_assistant.api import app, get_client
from latitud_assistant.auth import (
    DailyQuota,
    User,
    UserCache,
    get_latitud,
    get_quota,
    get_user_cache,
)

client = TestClient(app)

ASK = {"question": "¿Cómo comparto una clase?"}
EVENT = {"id": 1, "name": "Revolución de Mayo", "date": "1810", "era": "modern"}
NO_ISSUES = '{"issues": []}'  # lo que contesta Claude en /review/content


class FakeLatitud:
    """La API Go simulada, solo con GET /api/auth/me."""

    def __init__(self) -> None:
        # token → (id, rol, plan de su organización)
        self.users = {
            "docente-inst": (5, "teacher", "institucional"),
            "otro-docente-inst": (6, "teacher", "institucional"),
            "admin-inst": (7, "admin", "institucional"),
            "alumno-inst": (8, "student", "institucional"),
            "docente-plan-docente": (9, "teacher", "docente"),
            "docente-gratis": (10, "teacher", "free"),
        }
        self.calls = 0
        self.status: int | None = None  # para forzar un error
        self.client = httpx2.AsyncClient(
            base_url="https://latitud.test",
            transport=httpx2.MockTransport(self._respond),
        )

    def _respond(self, request: httpx2.Request) -> httpx2.Response:
        self.calls += 1
        assert request.url.path == "/api/auth/me"
        if self.status is not None:
            return httpx2.Response(self.status, json={"error": "simulado"})
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if token not in self.users:
            return httpx2.Response(401, json={"error": "Token inválido o expirado"})
        user_id, role, plan = self.users[token]
        user = {"id": user_id, "name": "Ana", "role": role, "org_plan": plan}
        return httpx2.Response(200, json={"user": user})


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def latitud(fake_claude):
    """Claude y Latitud simulados, un caché vacío y un cupo de 2 consultas."""
    fake = FakeLatitud()
    app.dependency_overrides[get_client] = lambda: fake_claude.client
    app.dependency_overrides[get_latitud] = lambda: fake.client
    cache = UserCache()
    app.dependency_overrides[get_user_cache] = lambda: cache
    fake.quota = DailyQuota(limit=2)
    app.dependency_overrides[get_quota] = lambda: fake.quota
    yield fake
    app.dependency_overrides.clear()


# ─────────────────────────────────────────────────────────────────────────────
# QUIÉN PUEDE USARLO
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("token", ["docente-inst", "admin-inst"])
def test_docentes_y_admins_institucionales_pueden_usarlo(latitud, token):
    response = client.post("/ask", json=ASK, headers=auth(token))
    assert response.status_code == 200


def test_sin_token_pide_iniciar_sesion(latitud, fake_claude):
    response = client.post("/ask", json=ASK)
    assert response.status_code == 401
    assert "Iniciá sesión" in response.json()["detail"]
    assert latitud.calls == 0  # ni siquiera se consultó a la API de Go
    assert fake_claude.requests == []


def test_token_que_latitud_no_reconoce(latitud, fake_claude):
    response = client.post("/ask", json=ASK, headers=auth("vencido"))
    assert response.status_code == 401
    assert fake_claude.requests == []


def test_alumno_no_puede_usarlo(latitud, fake_claude):
    response = client.post("/ask", json=ASK, headers=auth("alumno-inst"))
    assert response.status_code == 403
    assert "docentes" in response.json()["detail"]
    assert fake_claude.requests == []


@pytest.mark.parametrize("token", ["docente-plan-docente", "docente-gratis"])
def test_otros_planes_no_lo_incluyen(latitud, fake_claude, token):
    response = client.post("/ask", json=ASK, headers=auth(token))
    assert response.status_code == 403
    assert "plan Institucional" in response.json()["detail"]
    assert fake_claude.requests == []


@pytest.mark.parametrize("status", [500, 502])
def test_si_latitud_falla_no_deja_pasar(latitud, fake_claude, status):
    latitud.status = status
    response = client.post("/ask", json=ASK, headers=auth("docente-inst"))
    assert response.status_code == 503
    assert "simulado" not in response.text
    assert fake_claude.requests == []


def test_review_content_tambien_pide_login(latitud, fake_claude):
    fake_claude.text = NO_ISSUES
    body = {"events": [EVENT]}
    assert client.post("/review/content", json=body).status_code == 401
    response = client.post("/review/content", json=body, headers=auth("docente-inst"))
    assert response.status_code == 200


def test_las_rutas_sin_costo_no_piden_login():
    assert client.get("/health").status_code == 200
    assert client.post("/review", json={"events": [EVENT]}).status_code == 200


# ─────────────────────────────────────────────────────────────────────────────
# CACHÉ DEL USUARIO
# ─────────────────────────────────────────────────────────────────────────────
def test_no_consulta_a_latitud_en_cada_pedido(latitud):
    client.post("/ask", json=ASK, headers=auth("docente-inst"))
    client.post("/ask", json=ASK, headers=auth("docente-inst"))
    assert latitud.calls == 1


def test_el_cache_vence():
    clock = [0.0]
    cache = UserCache(seconds=300, now=lambda: clock[0])
    user = User(id=5, role="teacher", plan="institucional")
    cache.put("token", user)
    assert cache.get("token") == user

    clock[0] = 301  # pasaron 5 minutos: hay que volver a preguntar
    assert cache.get("token") is None


def test_el_cache_no_guarda_el_token_en_claro():
    cache = UserCache()
    cache.put("secreto", User(id=5, role="teacher", plan="institucional"))
    assert "secreto" not in cache._users


# ─────────────────────────────────────────────────────────────────────────────
# CUPO
# ─────────────────────────────────────────────────────────────────────────────
def test_corta_al_llegar_al_limite(latitud, fake_claude):
    # Las dos rutas descuentan del mismo cupo.
    fake_claude.text = NO_ISSUES
    headers = auth("docente-inst")
    for _ in range(2):
        response = client.post(
            "/review/content", json={"events": [EVENT]}, headers=headers
        )
        assert response.status_code == 200

    response = client.post("/ask", json=ASK, headers=headers)
    assert response.status_code == 429
    assert "límite de 2" in response.json()["detail"]
    assert len(fake_claude.requests) == 2  # la tercera no llegó a Claude


def test_el_cupo_es_por_usuario(latitud):
    for _ in range(2):
        client.post("/ask", json=ASK, headers=auth("docente-inst"))
    response = client.post("/ask", json=ASK, headers=auth("otro-docente-inst"))
    assert response.status_code == 200


def test_si_claude_falla_devuelve_la_consulta(latitud, fake_claude):
    fake_claude.status = 500
    response = client.post("/ask", json=ASK, headers=auth("docente-inst"))
    assert response.status_code == 503
    assert latitud.quota.used(5) == 0


def test_un_pedido_invalido_no_gasta_cupo(latitud):
    response = client.post("/ask", json={"question": ""}, headers=auth("docente-inst"))
    assert response.status_code == 422
    assert latitud.quota.used(5) == 0


def test_el_cupo_se_renueva_al_otro_dia():
    today = date(2026, 12, 16)
    quota = DailyQuota(limit=1, today=lambda: today)
    quota.take(5)
    with pytest.raises(HTTPException):
        quota.take(5)

    today = date(2026, 12, 17)
    quota.take(5)  # no lanza: es otro día
    assert quota.used(5) == 1


def test_give_back_nunca_deja_el_contador_negativo():
    quota = DailyQuota(limit=3)
    quota.give_back(5)
    assert quota.used(5) == 0


def test_el_limite_se_configura_con_una_variable(monkeypatch):
    monkeypatch.setenv("ASSISTANT_DAILY_LIMIT", "7")
    get_quota.cache_clear()
    try:
        assert get_quota().limit == 7
    finally:
        get_quota.cache_clear()
