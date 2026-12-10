# tests/test_assistant.py
#
# Prueba NUESTRO código alrededor de Claude: qué le mandamos, cómo leemos la
# respuesta y qué hacemos si falla. No prueba si Claude responde BIEN: eso no
# es sí o no, y se mide con las evaluaciones de la semana 6.

import asyncio

import pytest

from latitud_assistant.assistant import AssistantError, ask


def run_ask(fake_claude, question="¿Cómo comparto una clase?"):
    # Un test común no puede usar `await`. asyncio.run() ejecuta la función
    # async de principio a fin y devuelve su resultado.
    return asyncio.run(ask(fake_claude.client, question))


def test_ask_devuelve_la_respuesta(fake_claude):
    answer = run_ask(fake_claude)
    assert answer.answer == "Tocá el botón 🔗."
    assert answer.found is True


def test_ask_calcula_el_costo(fake_claude):
    # 1000 de entrada × 0,10/millón + 200 de salida × 0,50/millón = 0,0002.
    # approx() compara con tolerancia: los decimales en binario no son
    # exactos (0.1 + 0.2 != 0.3, igual que con double en Java).
    assert run_ask(fake_claude).cost_usd == pytest.approx(0.0002)


def test_ask_manda_la_pregunta_y_la_guia(fake_claude):
    run_ask(fake_claude, "¿Cómo creo un curso?")
    [request] = fake_claude.requests
    assert request["messages"] == [{"role": "user", "content": "¿Cómo creo un curso?"}]
    assert "COMPARTIR UNA CLASE" in request["system"]


# 400 = sin saldo, 401 = clave inválida, 429 = demasiados pedidos, 500 = caída.
@pytest.mark.parametrize("status", [400, 401, 429, 500])
def test_errores_de_la_api(fake_claude, status):
    fake_claude.status = status
    # pytest.raises verifica que el bloque tire esa excepción (≈ assertThrows).
    with pytest.raises(AssistantError):
        run_ask(fake_claude)


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal"])
def test_respuesta_incompleta(fake_claude, stop_reason):
    fake_claude.stop_reason = stop_reason
    with pytest.raises(AssistantError):
        run_ask(fake_claude)


def test_formato_inesperado(fake_claude):
    fake_claude.text = "esto no es JSON"
    with pytest.raises(AssistantError):
        run_ask(fake_claude)
