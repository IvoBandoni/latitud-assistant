# evals/ask/run.py
#
# Corre la eval de /ask contra el Claude DE VERDAD. Gasta saldo: unos
# centavos de dólar por corrida completa.
#
#   python -m evals.ask.run                      → corre los 33 casos
#   python -m evals.ask.run --only u03 v07       → solo los que empiezan así
#   python -m evals.ask.run --variant v1         → guarda en otra carpeta,
#                                                  para comparar con baseline
#   python -m evals.ask.run --model claude-sonnet-5-5 --variant sonnet
#                                                → responde otro modelo (el
#                                                  juez es siempre el mismo)
#
# Si se corta en el medio, volver a correrlo sigue desde donde quedó: los
# casos ya calificados no se repiten (ni se vuelven a pagar).
#
# Escribe en evals/ask/results/<variante>/:
#   results.jsonl  → una línea por caso: la nota, el costo, el tiempo
#   traces/        → la conversación completa de cada caso, para leerla
#   errors.jsonl   → los casos que fallaron por algo que no es la respuesta
#                    (la API caída, el juez sin veredicto): no cuentan como 0

"""Eval de /ask: le pregunta a Claude cada caso y califica la respuesta."""

import argparse
import asyncio
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from evals.ask.grading import Case, JudgeError, grade, judge, load_cases, points
from latitud_assistant.assistant import SYSTEM_PROMPT, ask
from latitud_assistant.claude import MODEL, PRICES, AssistantError, cost

HERE = Path(__file__).parent
RESULTS = HERE / "results"

STATE = {
    "metrics": [
        {"id": "pasa", "label": "Pasa", "kind": "binary"},
        {"id": "found", "label": "Found", "kind": "binary"},
        {"id": "citas", "label": "Citas", "kind": "binary"},
        {"id": "texto", "label": "Texto", "kind": "binary"},
    ],
    "perf_fields": [
        {"id": "cost_usd", "label": "Costo", "unit": "USD"},
        {"id": "latency_s", "label": "Tiempo", "unit": "s"},
    ],
    "prices": {m: {"in": p.input, "out": p.output} for m, p in PRICES.items()},
}


# ─────────────────────────────────────────────────────────────────────────────
# UN CASO
# ─────────────────────────────────────────────────────────────────────────────
async def run_case(
    client: anthropic.AsyncAnthropic, case: Case, rep: int, model: str, timeout: float
) -> dict:
    """Pregunta, califica y devuelve la fila de results.jsonl."""
    start = time.monotonic()
    # wait_for corta si tarda más que `timeout`: un pedido colgado no puede
    # trabar toda la corrida.
    answer = await asyncio.wait_for(ask(client, case.question, model), timeout)
    latency = time.monotonic() - start

    # Si la API respondió con otro modelo, la comparación ya no vale.
    if answer.model != model:
        raise AssistantError(f"respondió {answer.model}, se pidió {model}")

    judgement = await asyncio.wait_for(judge(client, case, answer.answer), timeout)
    cited = [source.video_id for source in answer.sources]
    texts = dict(points(case))
    return {
        "prompt_id": case.id,
        "rep": rep,
        "prompt": case.question,
        "tags": list(case.tags),
        "status": "ok",
        "stop_reason": "end_turn",  # ask() falla con cualquier otro
        "grade": grade(case, answer.found, cited, judgement.present),
        "explanation": {
            "texto": "\n".join(
                f"[{pid}] {'sí' if judgement.present[pid] else 'no'}: {texts[pid]}"
                f" → {judgement.reasons[pid]}"
                for pid in judgement.present
            )
        },
        "model": answer.model,
        "usage": {
            "input_tokens": answer.input_tokens,
            "output_tokens": answer.output_tokens,
            "cache_read_tokens": answer.cache_read_tokens,
            "cache_write_tokens": answer.cache_write_tokens,
        },
        "cost_usd": round(answer.cost_usd, 6),
        "judge_model": judgement.model,
        "judge_usage": {
            "input_tokens": judgement.input_tokens,
            "output_tokens": judgement.output_tokens,
        },
        "latency_s": round(latency, 2),
        "meta": {
            "found": answer.found,
            "cited": cited,
            # Los puntos opcionales (b1..): no cuentan para `pasa`.
            "nice": {pid: ok for pid, ok in judgement.present.items() if pid[0] == "b"},
        },
        "_answer": answer.answer,  # para la traza; no va a results.jsonl
        "_sources": [source.url for source in answer.sources],
    }


def write_trace(folder: Path, row: dict) -> None:
    # El formato que lee el reporte: una lista de turnos de la conversación.
    reply = row["_answer"]
    if row["_sources"]:
        reply += "\n\nVideos:\n" + "\n".join(f"- {url}" for url in row["_sources"])
    reply += f"\n\n(found = {row['meta']['found']})"
    turns = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": row["prompt"]},
        {"role": "assistant", "content": reply},
    ]
    path = folder / "traces" / f"{row['prompt_id']}_rep{row['rep']}.json"
    path.write_text(json.dumps(turns, ensure_ascii=False, indent=2), encoding="utf-8")


# ─────────────────────────────────────────────────────────────────────────────
# TODOS LOS CASOS
# ─────────────────────────────────────────────────────────────────────────────
def done_keys(folder: Path) -> set[tuple[str, int]]:
    """Los (caso, repetición) que ya tienen nota, para no repetirlos."""
    path = folder / "results.jsonl"
    if not path.exists():
        return set()
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return {(row["prompt_id"], row["rep"]) for row in rows}


def check_model(folder: Path, model: str) -> None:
    """Corta si la carpeta ya tiene notas de otro modelo.

    Sin esto, `--model` con una --variant ya usada mezclaría dos modelos en
    la misma nota (y saltearía los casos "ya hechos" por el otro).
    """
    path = folder / "results.jsonl"
    if not path.exists():
        return
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    others = {row["model"] for row in rows} - {model}
    if others:
        raise SystemExit(
            f"{folder} tiene resultados de {', '.join(sorted(others))}, no de {model}."
            " Usá otra --variant."
        )


def append(path: Path, row: dict) -> None:
    # Una línea por caso, apenas termina: si el programa se corta, lo ya
    # escrito queda.
    clean = {k: v for k, v in row.items() if not k.startswith("_")}
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(clean, ensure_ascii=False) + "\n")


async def run_all(args: argparse.Namespace) -> Path:
    folder = RESULTS / args.variant
    (folder / "traces").mkdir(parents=True, exist_ok=True)
    # Le dice al reporte qué notas hay y cuál es la principal (la primera).
    (RESULTS / "_state.json").write_text(json.dumps(STATE, indent=2), encoding="utf-8")

    cases = load_cases(HERE / "cases.json")
    if args.only:
        cases = [c for c in cases if c.id.startswith(tuple(args.only))]
    check_model(folder, args.model)
    done = done_keys(folder)
    todo = [
        (case, rep)
        for case in cases
        for rep in range(args.reps)
        if (case.id, rep) not in done
    ]
    print(f"{len(todo)} por correr ({len(done)} ya hechos) en {folder}")

    # Reintenta solo los errores pasajeros (429, 5xx), esperando un poco más
    # cada vez: eso lo hace el SDK.
    # `async with` cierra las conexiones al terminar (≈ try-with-resources).
    # Sin eso, en Windows aparecen errores de "Event loop is closed" al salir.
    async with anthropic.AsyncAnthropic(max_retries=4) as client:
        await _run_todo(client, todo, folder, args)
    return folder


async def _run_todo(
    client: anthropic.AsyncAnthropic,
    todo: list[tuple[Case, int]],
    folder: Path,
    args: argparse.Namespace,
) -> None:
    # Un SEMÁFORO deja pasar como mucho N a la vez (≈ java.util.concurrent
    # .Semaphore): corremos en paralelo sin pasarnos del límite de la API.
    limit = asyncio.Semaphore(args.concurrency)

    async def one(case: Case, rep: int) -> None:
        async with limit:
            try:
                row = await run_case(client, case, rep, args.model, args.timeout)
            # En Python 3.10, wait_for tira asyncio.TimeoutError, que recién
            # en 3.11 pasa a ser el mismo TimeoutError de siempre.
            except (AssistantError, JudgeError, asyncio.TimeoutError) as error:
                if isinstance(error, AssistantError):
                    kind = "asistente"
                elif isinstance(error, JudgeError):
                    kind = "juez"
                else:
                    kind = "tiempo"
                append(
                    folder / "errors.jsonl",
                    {
                        "prompt_id": case.id,
                        "rep": rep,
                        "class": kind,
                        "error": str(error),
                    },
                )
                print(f"  ✗ {case.id}: error de {kind}: {error}")
                return
            write_trace(folder, row)
            append(folder / "results.jsonl", row)
            mark = "✓" if row["grade"]["pasa"] else "✗"
            print(f"  {mark} {case.id} {row['grade']}")

    # gather() lanza todas las corrutinas y espera a que terminen todas
    # (≈ CompletableFuture.allOf).
    await asyncio.gather(*(one(case, rep) for case, rep in todo))


# ─────────────────────────────────────────────────────────────────────────────
# RESUMEN
# ─────────────────────────────────────────────────────────────────────────────
def wilson(passed: int, n: int) -> tuple[float, float]:
    """Intervalo de confianza del 95 % para un porcentaje de aciertos.

    Con pocos casos el porcentaje "baila" mucho: 27/33 puede ser cualquier
    cosa entre ~66 % y ~91 %. Dos versiones cuyos intervalos se pisan no
    se pueden dar por distintas.
    """
    if n == 0:
        return 0.0, 0.0
    z, p = 1.96, passed / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return center - half, center + half


def summarize(folder: Path) -> None:
    path = folder / "results.jsonl"
    if not path.exists():
        print("Sin resultados todavía.")
        return
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    n = len(rows)
    passed = sum(row["grade"]["pasa"] for row in rows)
    low, high = wilson(passed, n)
    print(f"\nPasa: {passed}/{n} = {passed / n:.0%} (IC 95 %: {low:.0%}–{high:.0%})")
    for part in ("found", "citas", "texto"):
        ok = sum(row["grade"][part] for row in rows)
        print(f"  {part:6} {ok}/{n}")

    by_type: dict[str, list[int]] = defaultdict(list)
    for row in rows:
        by_type[row["tags"][0]].append(row["grade"]["pasa"])
    for kind, grades in by_type.items():
        print(f"  {kind:14} {sum(grades)}/{len(grades)}")

    app_cost = sum(cost(r["model"], **r["usage"]) for r in rows)
    judge_cost = sum(cost(r["judge_model"], **r["judge_usage"]) for r in rows)
    latencies = sorted(row["latency_s"] for row in rows)
    print(
        f"Costo: asistente USD {app_cost:.4f} (USD {app_cost / n:.5f} por pregunta)"
        f" + juez USD {judge_cost:.4f}"
    )
    print(
        f"Tiempo de respuesta: mediana {latencies[n // 2]:.1f} s, máximo {latencies[-1]:.1f} s"
    )

    errors = folder / "errors.jsonl"
    if errors.exists():
        count = len(errors.read_text(encoding="utf-8").splitlines())
        print(f"⚠ {count} intentos con error (no cuentan en la nota): ver {errors}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", default="baseline", help="carpeta de resultados")
    parser.add_argument(
        "--reps", type=int, default=1, help="veces que se corre cada caso"
    )
    parser.add_argument(
        "--model",
        default=MODEL,
        choices=sorted(PRICES),
        help=f"quién responde (default: {MODEL}, el de la API)",
    )
    parser.add_argument("--only", nargs="*", help="solo los casos cuyo id empieza así")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument(
        "--timeout", type=float, default=120, help="segundos por llamada"
    )
    args = parser.parse_args()

    # En Windows la consola usa cp1252 cuando la salida va a un pipe o a un
    # archivo, y no puede imprimir ✓ ni ✗: se caía en el primer caso.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    # Lee ANTHROPIC_API_KEY del archivo .env, como hace uvicorn con --env-file.
    load_dotenv()
    folder = asyncio.run(run_all(args))
    summarize(folder)


# Este bloque corre solo si se ejecuta el archivo, no si se lo importa
# (≈ public static void main).
if __name__ == "__main__":
    main()
