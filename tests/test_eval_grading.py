# tests/test_eval_grading.py
#
# Prueba la CALIFICACIÓN de la eval, sin llamar a Claude. Una eval con un
# error en la nota es peor que no tener eval: da un número que parece
# confiable y no lo es.

import asyncio
import json
from pathlib import Path

import pytest

from evals.ask.grading import (
    Case,
    JudgeError,
    citations_ok,
    grade,
    judge,
    load_cases,
    points,
    text_ok,
)
from latitud_assistant.guides import load_guides

CASES = load_cases(Path("evals/ask/cases.json"))
VIDEOS = {guide.video_id for guide in load_guides()}


def make_case(**changes) -> Case:
    base = dict(
        id="x",
        tags=("responde",),
        question="?",
        found=True,
        must_cite=(),
        may_cite=(),
        must=("dice A",),
        must_not=("dice B",),
    )
    return Case(**{**base, **changes})


# ─────────────────────────────────────────────────────────────────────────────
# LOS CASOS
# ─────────────────────────────────────────────────────────────────────────────
def test_los_casos_estan_bien_armados():
    ids = [case.id for case in CASES]
    assert len(ids) == len(set(ids))
    for case in CASES:
        assert case.tags[0] in {"responde", "no-esta", "fuera-de-tema"}, case.id
        assert case.must, case.id
        assert set(case.must_cite) | set(case.may_cite) <= VIDEOS, case.id
        # Si no sabe la respuesta, el código no devuelve citas: no se pueden exigir.
        assert case.found or not case.must_cite, case.id


# ═══════════════════════════════════════════════════════════════════
# ORÁCULO Y NULO
# ═══════════════════════════════════════════════════════════════════
# Los dos controles mínimos de cualquier eval:
#   oráculo → una respuesta perfecta tiene que sacar 100 % en TODOS los casos
#   nulo    → una respuesta vacía tiene que sacar 0 % en todos
# Si el oráculo no saca 100 %, hay un caso imposible de aprobar. Si el nulo
# saca algo, hay un caso que se aprueba sin responder nada.
# ═══════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_oraculo_aprueba(case):
    present = {pid: pid[0] == "m" for pid, _ in points(case)}
    cited = list(case.must_cite[:1])
    assert grade(case, case.found, cited, present)["pasa"] == 1


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_nulo_desaprueba(case):
    present = {pid: False for pid, _ in points(case)}
    assert grade(case, not case.found, [], present)["pasa"] == 0


# ─────────────────────────────────────────────────────────────────────────────
# CITAS Y TEXTO
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("must_cite", "may_cite", "cited", "ok"),
    [
        ((), (), [], True),  # nada que citar, no citó
        (("A",), (), ["A"], True),
        (("A",), (), [], False),  # tenía que citar A
        (("A",), (), ["A", "B"], False),  # B no tiene que ver
        ((), ("B",), ["B"], True),  # B estaba permitido
        ((), ("B",), [], True),  # y no era obligatorio
        (("A", "C"), (), ["C"], True),  # alcanza con uno de los obligatorios
    ],
)
def test_citas(must_cite, may_cite, cited, ok):
    case = make_case(must_cite=must_cite, may_cite=may_cite)
    assert citations_ok(case, cited) is ok


def test_texto_exige_los_must_y_ninguno_de_los_must_not():
    assert text_ok({"m1": True, "n1": False})
    assert not text_ok({"m1": False, "n1": False})  # le faltó decir A
    assert not text_ok({"m1": True, "n1": True})  # dijo B, que no podía


def test_los_nice_no_cuentan():
    assert text_ok({"m1": True, "n1": False, "b1": False})


# ─────────────────────────────────────────────────────────────────────────────
# EL JUEZ (con el Claude simulado)
# ─────────────────────────────────────────────────────────────────────────────
def verdict(*checks):
    return json.dumps(
        {"checks": [{"id": i, "reason": "porque sí", "present": p} for i, p in checks]}
    )


def test_juez_devuelve_un_veredicto_por_punto(fake_claude):
    fake_claude.text = verdict(("m1", True), ("n1", False))
    result = asyncio.run(judge(fake_claude.client, make_case(), "una respuesta"))
    assert result.present == {"m1": True, "n1": False}
    [request] = fake_claude.requests
    assert request["model"] == "claude-sonnet-5-5"
    # La respuesta va marcada como datos a evaluar, no como instrucciones.
    assert (
        "<respuesta>\nuna respuesta\n</respuesta>" in request["messages"][0]["content"]
    )


@pytest.mark.parametrize(
    "text",
    [
        verdict(("m1", True)),  # le faltó un punto
        verdict(("m1", True), ("n1", False), ("m9", True)),  # inventó uno
        "esto no es JSON",
    ],
)
def test_juez_con_veredicto_inutil(fake_claude, text):
    fake_claude.text = text
    with pytest.raises(JudgeError):
        asyncio.run(judge(fake_claude.client, make_case(), "una respuesta"))


def test_juez_con_la_api_caida(fake_claude):
    fake_claude.status = 500
    with pytest.raises(JudgeError):
        asyncio.run(judge(fake_claude.client, make_case(), "una respuesta"))
