# tests/test_auth.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿CÓMO SE PRUEBA EL LOGIN SIN LA API DE GO?
# ═══════════════════════════════════════════════════════════════════
# Fabricamos los tokens nosotros, con una JWT_SECRET de prueba y los
# mismos datos que pone GenerateToken() en Go. Si el asistente acepta
# estos tokens, acepta los de Latitud: la firma HS256 es un estándar,
# no importa en qué lenguaje se calcule.
#
# Las rutas se prueban de punta a punta (token → login → cupo → Claude
# simulado). La clase DailyQuota se prueba además sola, abajo.
# ═══════════════════════════════════════════════════════════════════

import time
from datetime import date

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from latitud_assistant.api import app, get_client
from latitud_assistant.auth import DailyQuota, get_quota

client = TestClient(app)

SECRET = "clave-de-prueba-de-al-menos-32-bytes!!"
ASK = {"question": "¿Cómo comparto una clase?"}
EVENT = {"id": 1, "name": "Revolución de Mayo", "date": "1810", "era": "modern"}
NO_ISSUES = '{"issues": []}'  # lo que contesta Claude en /review/content


def token(
    role="teacher",
    user_id=5,
    secret=SECRET,
    expires_in=3600,
    algorithm="HS256",
    **extra,
):
    """Un token con la forma de los que emite la API de Go."""
    claims = {"user_id": user_id, "role": role, "org_id": 1, "course_id": None, **extra}
    if expires_in is not None:
        claims["exp"] = int(time.time()) + expires_in
    return jwt.encode(claims, secret, algorithm=algorithm)


def auth(value):
    return {"Authorization": f"Bearer {value}"}


@pytest.fixture
def quota(fake_claude, monkeypatch):
    """Claude simulado, la clave de prueba y un cupo chico de 2 consultas."""
    monkeypatch.setenv("JWT_SECRET", SECRET)
    app.dependency_overrides[get_client] = lambda: fake_claude.client
    small = DailyQuota(limit=2)
    app.dependency_overrides[get_quota] = lambda: small
    yield small
    app.dependency_overrides.clear()


# ─────────────────────────────────────────────────────────────────────────────
# LOGIN
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("role", ["teacher", "admin"])
def test_docentes_y_admins_pueden_usar_el_asistente(quota, role):
    response = client.post("/ask", json=ASK, headers=auth(token(role=role)))
    assert response.status_code == 200


def test_sin_token_pide_iniciar_sesion(quota, fake_claude):
    response = client.post("/ask", json=ASK)
    assert response.status_code == 401
    assert "Iniciá sesión" in response.json()["detail"]
    assert fake_claude.requests == []  # no se gastó nada


@pytest.mark.parametrize(
    "bad_token",
    [
        pytest.param(
            token(secret="otra-clave-de-al-menos-32-bytes!!!!"), id="otra firma"
        ),
        pytest.param(token(expires_in=-60), id="vencido"),
        pytest.param(token(expires_in=None), id="sin vencimiento"),
        pytest.param(token(algorithm="none", secret=None), id="sin firma (alg none)"),
        pytest.param(token(user_id=None), id="sin usuario"),
        pytest.param("no-es-un-token", id="basura"),
    ],
)
def test_rechaza_tokens_invalidos(quota, fake_claude, bad_token):
    response = client.post("/ask", json=ASK, headers=auth(bad_token))
    assert response.status_code == 401
    assert fake_claude.requests == []


@pytest.mark.parametrize("role", ["student", "social", "premium"])
def test_otros_roles_no_pueden_usarlo(quota, fake_claude, role):
    response = client.post("/ask", json=ASK, headers=auth(token(role=role)))
    assert response.status_code == 403
    assert fake_claude.requests == []


def test_sin_jwt_secret_no_deja_pasar_a_nadie(quota, fake_claude, monkeypatch):
    monkeypatch.delenv("JWT_SECRET")
    response = client.post("/ask", json=ASK, headers=auth(token()))
    assert response.status_code == 503
    assert fake_claude.requests == []


def test_review_content_tambien_pide_login(quota, fake_claude):
    fake_claude.text = NO_ISSUES
    body = {"events": [EVENT]}
    assert client.post("/review/content", json=body).status_code == 401
    response = client.post("/review/content", json=body, headers=auth(token()))
    assert response.status_code == 200


def test_las_rutas_sin_costo_no_piden_login():
    assert client.get("/health").status_code == 200
    assert client.post("/review", json={"events": [EVENT]}).status_code == 200


# ─────────────────────────────────────────────────────────────────────────────
# CUPO
# ─────────────────────────────────────────────────────────────────────────────
def test_corta_al_llegar_al_limite(quota, fake_claude):
    # Las dos rutas descuentan del mismo cupo.
    fake_claude.text = NO_ISSUES
    headers = auth(token())
    for _ in range(2):
        response = client.post(
            "/review/content", json={"events": [EVENT]}, headers=headers
        )
        assert response.status_code == 200

    response = client.post("/ask", json=ASK, headers=headers)
    assert response.status_code == 429
    assert "límite de 2" in response.json()["detail"]
    assert len(fake_claude.requests) == 2  # la tercera no llegó a Claude


def test_el_cupo_es_por_usuario(quota):
    for _ in range(2):
        client.post("/ask", json=ASK, headers=auth(token(user_id=5)))
    response = client.post("/ask", json=ASK, headers=auth(token(user_id=6)))
    assert response.status_code == 200


def test_si_claude_falla_devuelve_la_consulta(quota, fake_claude):
    fake_claude.status = 500
    response = client.post("/ask", json=ASK, headers=auth(token()))
    assert response.status_code == 503
    assert quota.used(5) == 0


def test_un_pedido_invalido_no_gasta_cupo(quota):
    response = client.post("/ask", json={"question": ""}, headers=auth(token()))
    assert response.status_code == 422
    assert quota.used(5) == 0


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
