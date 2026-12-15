# tests/test_assistant.py
#
# Prueba NUESTRO código alrededor de Claude: qué le mandamos, cómo leemos la
# respuesta y qué hacemos si falla. No prueba si Claude responde BIEN: eso no
# es sí o no, y se mide con las evaluaciones de la semana 6.

import asyncio
import json

import pytest

from latitud_assistant.assistant import MAX_SOURCES, AssistantError, ask

# Un paso real de la guía crear-curso.md: el "+" de la fila de cursos, en 0:05.
CURSO = "8B7ncZ3Wa2w"


def run_ask(fake_claude, question="¿Cómo comparto una clase?"):
    # Un test común no puede usar `await`. asyncio.run() ejecuta la función
    # async de principio a fin y devuelve su resultado.
    return asyncio.run(ask(fake_claude.client, question))


def cite(fake_claude, *sources, found=True):
    # *sources junta todos los argumentos sueltos en una tupla (≈ varargs).
    fake_claude.text = json.dumps(
        {
            "found": found,
            "answer": "Tocá el +.",
            "sources": [{"video_id": v, "seconds": s} for v, s in sources],
        }
    )


def test_ask_devuelve_la_respuesta(fake_claude):
    answer = run_ask(fake_claude)
    assert answer.answer == "Tocá el botón 🔗."
    assert answer.found is True


def test_ask_calcula_el_costo(fake_claude):
    # Sonnet: 1000 de entrada × 2/millón + 200 de salida × 10/millón = 0,004.
    # approx() compara con tolerancia: los decimales en binario no son
    # exactos (0.1 + 0.2 != 0.3, igual que con double en Java).
    assert run_ask(fake_claude).cost_usd == pytest.approx(0.004)


def test_ask_cobra_el_cache_mas_barato(fake_claude):
    fake_claude.usage = {
        "input_tokens": 30,
        "output_tokens": 200,
        "cache_read_input_tokens": 5000,
        "cache_creation_input_tokens": 0,
    }
    answer = run_ask(fake_claude)
    assert answer.cache_read_tokens == 5000
    # 30 × 2 + 200 × 10 + 5000 × 0,10 = 2560 por millón.
    assert answer.cost_usd == pytest.approx(0.00256)


def test_ask_cobra_al_precio_del_que_respondio(fake_claude):
    # La evaluación con Haiku: la cuenta va con los precios de Haiku.
    fake_claude.model = "claude-haiku-5-5"
    answer = asyncio.run(ask(fake_claude.client, "hola", "claude-haiku-5-5"))
    assert answer.cost_usd == pytest.approx(0.0002)


def test_ask_manda_la_pregunta_y_la_guia(fake_claude):
    run_ask(fake_claude, "¿Cómo creo un curso?")
    [request] = fake_claude.requests
    assert request["messages"] == [{"role": "user", "content": "¿Cómo creo un curso?"}]
    [system] = request["system"]
    assert "COMPARTIR UNA CLASE" in system["text"]
    # Las guías de los videos, con el segundo de cada paso.
    assert f'<video id="{CURSO}"' in system["text"]
    assert '[5] En el panel, tocar el botón "+"' in system["text"]


def test_ask_marca_el_prompt_para_el_cache(fake_claude):
    run_ask(fake_claude, "¿Cómo creo un curso?")
    [request] = fake_claude.requests
    [system] = request["system"]
    assert system["cache_control"] == {"type": "ephemeral"}
    # La pregunta va DESPUÉS de la marca: si estuviera adentro, cada pregunta
    # sería un prompt distinto y el caché nunca acertaría.
    assert "¿Cómo creo un curso?" not in system["text"]


def test_ask_pide_modelo_de_respaldo_para_sonnet(fake_claude):
    run_ask(fake_claude)
    [request] = fake_claude.requests
    assert request["fallbacks"] == [{"model": "claude-sonnet-5"}]


def test_ask_no_pide_respaldo_para_haiku(fake_claude):
    # Haiku no tiene respaldo: mandarle `fallbacks` daría un 400.
    fake_claude.model = "claude-haiku-5-5"
    asyncio.run(ask(fake_claude.client, "hola", "claude-haiku-5-5"))
    [request] = fake_claude.requests
    assert "fallbacks" not in request


def test_ask_pide_las_citas_en_el_esquema(fake_claude):
    run_ask(fake_claude)
    [request] = fake_claude.requests
    schema = request["output_config"]["format"]["schema"]
    assert "sources" in schema["required"]
    # La API exige additionalProperties: false también en el objeto anidado.
    [source] = schema["$defs"].values()
    assert source["additionalProperties"] is False


# ─────────────────────────────────────────────────────────────────────────────
# CITAS
# ─────────────────────────────────────────────────────────────────────────────
def test_cita_valida_arma_el_enlace(fake_claude):
    cite(fake_claude, (CURSO, 5))
    [source] = run_ask(fake_claude).sources
    assert source.url == f"https://youtu.be/{CURSO}?t=5"
    assert source.title == "Cómo crear tu primer curso en Latitud App"
    assert "fila de cursos" in source.step


@pytest.mark.parametrize(
    "bad",
    [
        (CURSO, 7),  # el video existe, pero en 0:07 no empieza ningún paso
        ("xxxxxxxxxxx", 5),  # un video que no es de Latitud
    ],
)
def test_cita_invalida_se_descarta_sin_fallar(fake_claude, bad):
    cite(fake_claude, bad, (CURSO, 5))
    answer = run_ask(fake_claude)
    assert answer.answer == "Tocá el +."  # la respuesta llega igual
    assert [s.url for s in answer.sources] == [f"https://youtu.be/{CURSO}?t=5"]


def test_citas_repetidas_y_de_mas(fake_claude):
    cite(fake_claude, (CURSO, 5), (CURSO, 5), (CURSO, 4), (CURSO, 6), (CURSO, 13))
    urls = [s.url for s in run_ask(fake_claude).sources]
    assert len(urls) == MAX_SOURCES
    assert len(set(urls)) == len(urls)  # ninguna repetida
    assert urls[0].endswith("?t=5")  # respeta el orden de Claude


def test_dos_pasos_en_el_mismo_segundo_muestra_el_primero(fake_claude):
    # En plan-docente.md, 0:06 es la pantalla "Planes" y también el Plan Free.
    cite(fake_claude, ("Vw8vt7ABJ-M", 6))
    [source] = run_ask(fake_claude).sources
    assert source.step.startswith('Se abre la pantalla "Planes"')


def test_sin_respuesta_no_hay_citas(fake_claude):
    cite(fake_claude, (CURSO, 5), found=False)
    assert run_ask(fake_claude).sources == ()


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
