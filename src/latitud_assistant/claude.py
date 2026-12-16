# src/latitud_assistant/claude.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ UN MÓDULO APARTE?
# ═══════════════════════════════════════════════════════════════════
# Hasta la semana 6, todo lo de Claude vivía en assistant.py: había un
# solo uso. Con la revisión de clases (review_llm.py) aparece el segundo,
# y los dos necesitan lo mismo: modelo, precios, costo, la llamada con
# salida estructurada y el manejo de errores.
#
# Regla práctica: con UN uso, el código va donde se usa; con el SEGUNDO,
# se extrae. Extraer antes es adivinar qué va a ser común.
#
# Lo que cambia entre los dos (el prompt, el esquema, el esfuerzo) llega
# por parámetro. Lo que es igual queda acá una sola vez.
# ═══════════════════════════════════════════════════════════════════

"""Llamadas a Claude con salida estructurada, compartidas por los módulos."""

import logging
from dataclasses import dataclass
from typing import TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURACIÓN DEL MODELO
# ─────────────────────────────────────────────────────────────────────────────
# Sonnet. En las evaluaciones de la semana 6 pasó 95 de 99 casos contra 87
# de Haiku, sobre todo por responder mejor el texto. Cuesta unas 20 veces más
# por pregunta; se ofrece con el Plan Institucional, que lo cubre.
MODEL = "claude-sonnet-5-5"

# Si Sonnet 5.5 se niega a responder (sus filtros de seguridad pueden
# confundir una pregunta de historia sobre una guerra con algo peligroso),
# la API reintenta en el mismo pedido con este modelo. Sin esto, el docente
# recibiría un error.
FALLBACKS = {"claude-sonnet-5-5": "claude-sonnet-5"}


@dataclass(frozen=True)
class Prices:
    """USD por MILLÓN de tokens de un modelo."""

    input: float
    output: float
    cache_write: float  # escribir el prompt en el caché: 1,25 × la entrada
    cache_read: float  # leerlo del caché: mucho más barato que la entrada


# Van junto a los modelos porque cambian juntos:
# https://platform.claude.com/docs/en/about-claude/pricing
PRICES = {
    "claude-sonnet-5-5": Prices(
        input=2.00, output=10.00, cache_write=2.50, cache_read=0.10
    ),
    "claude-sonnet-5": Prices(
        input=2.00, output=10.00, cache_write=2.50, cache_read=0.20
    ),
    "claude-haiku-5-5": Prices(
        input=0.10, output=0.50, cache_write=0.125, cache_read=0.01
    ),
}


def cost(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float:
    """Lo que cuesta un pedido, en USD."""
    p = PRICES[model]
    total = (
        input_tokens * p.input
        + output_tokens * p.output
        + cache_read_tokens * p.cache_read
        + cache_write_tokens * p.cache_write
    )
    # (el guion bajo en 1_000_000 es solo para leer mejor el número, como en Java)
    return total / 1_000_000


# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ UNA EXCEPCIÓN PROPIA?
# ═══════════════════════════════════════════════════════════════════
# Pueden fallar muchas cosas: sin saldo, clave inválida, sin internet,
# respuesta cortada... A quien llama le alcanza con saber "Claude no pudo".
# Así api.py no necesita conocer los errores de Anthropic.
#
# Crear una excepción es heredar de Exception. Con el docstring alcanza: no
# necesita más código adentro.
#
# En Python no hay checked exceptions: ninguna función declara `throws`.
# ═══════════════════════════════════════════════════════════════════
class AssistantError(Exception):
    """Claude no pudo responder."""


@dataclass(frozen=True)
class Usage:
    """Quién respondió, cuántos tokens usó y cuánto costó."""

    model: str  # el que respondió de verdad (lo dice la API, no nuestra config)
    input_tokens: int  # los que NO salieron del caché
    output_tokens: int
    cache_read_tokens: int  # el prompt fijo, leído del caché
    cache_write_tokens: int  # el prompt fijo, guardado en el caché
    cost_usd: float


# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES UN TypeVar?
# ═══════════════════════════════════════════════════════════════════
# Es un GENÉRICO, como el <T> de Java. call_structured recibe la CLASE del
# modelo esperado (output_type) y devuelve un objeto de esa clase:
#
#   output, usage = await call_structured(..., output_type=_ClaudeOutput)
#   output.answer   ← el editor sabe que es un _ClaudeOutput
#
# bound=BaseModel ≈ <T extends BaseModel>: solo acepta modelos de Pydantic.
# ═══════════════════════════════════════════════════════════════════
T = TypeVar("T", bound=BaseModel)


async def call_structured(
    client: anthropic.AsyncAnthropic,
    *,  # lo que sigue va SIEMPRE por nombre: call_structured(c, system=...)
    system: str,
    user: str,
    output_type: type[T],
    model: str = MODEL,
    max_tokens: int,
    effort: str,
    cache: bool = False,
) -> tuple[T, Usage]:
    """Le pide a Claude un JSON con la forma de output_type.

    Tira AssistantError si no hay respuesta o no tiene esa forma.
    """
    # El modelo de respaldo es una función "beta" de la API: por eso
    # client.beta.messages y el permiso en `betas`. Un modelo sin respaldo
    # (Haiku) no puede recibir `fallbacks`: la API respondería 400.
    extra: dict = {}
    if model in FALLBACKS:
        extra = {
            "betas": ["server-side-fallback-2026-07-01"],
            "fallbacks": [{"model": FALLBACKS[model]}],
        }

    # ═══════════════════════════════════════════════════════════════
    # ¿QUÉ ES EL CACHÉ DE PROMPTS?
    # ═══════════════════════════════════════════════════════════════
    # Si el prompt es igual en todos los pedidos, la marca cache_control le
    # dice a la API "guardá todo hasta acá": durante 5 minutos, los pedidos
    # siguientes leen esa parte del caché a USD 0,10 el millón en vez de
    # 2,00. Guardarlo cuesta 1,25 × la entrada.
    #
    # Coincide BYTE por BYTE desde el principio: lo que cambia en cada
    # pedido (la pregunta, la clase) va después, en `messages`.
    #
    # Es opcional porque un prompt corto no se guarda (la API exige un
    # mínimo de tokens) y la marca no serviría de nada.
    # ═══════════════════════════════════════════════════════════════
    block: dict = {"type": "text", "text": system}
    if cache:
        block["cache_control"] = {"type": "ephemeral"}

    try:
        response = await client.beta.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=[block],
            messages=[{"role": "user", "content": user}],
            output_config={
                "effort": effort,
                # ═══════════════════════════════════════════════════════
                # ¿QUÉ ES LA SALIDA ESTRUCTURADA?
                # ═══════════════════════════════════════════════════════
                # Un LLM devuelve texto libre, y un programa necesita datos.
                # Le mandamos el ESQUEMA del modelo (sus campos y tipos) y la
                # API obliga a Claude a contestar con un JSON que lo cumple.
                # ═══════════════════════════════════════════════════════
                "format": {
                    "type": "json_schema",
                    "schema": output_type.model_json_schema(),
                },
            },
            **extra,  # ** desarma el diccionario en argumentos con nombre
        )
    # Los `except` se prueban en orden, del más específico al más general,
    # como los catch de Java. Los reintentos no los escribimos nosotros: el
    # SDK ya reintenta solo los errores pasajeros.
    except anthropic.APIStatusError as error:
        # La API contestó con un error: sin saldo, clave inválida, límite...
        logger.error("Claude respondió %s: %s", error.status_code, error.message)
        # `from error` conserva la causa original (≈ new X("...", cause)).
        raise AssistantError("Claude devolvió un error") from error
    except anthropic.AnthropicError as error:
        # Ni siquiera hubo respuesta: sin conexión, tardó demasiado...
        logger.error("No se pudo llamar a Claude: %s", error)
        raise AssistantError("No se pudo llamar a Claude") from error

    # stop_reason dice por qué terminó. "end_turn" es lo normal. Con
    # "max_tokens" el JSON quedó cortado, y con "refusal" se negaron el
    # modelo y también el de respaldo.
    if response.stop_reason != "end_turn":
        logger.error("Respuesta incompleta: stop_reason=%s", response.stop_reason)
        raise AssistantError("Claude no completó la respuesta")

    # `content` es una lista de bloques: puede haber uno de "pensamiento"
    # antes del texto, así que no sirve tomar content[0] a ciegas.
    text = "".join(block.text for block in response.content if block.type == "text")
    try:
        output = output_type.model_validate_json(text)
    except ValidationError as error:
        logger.error("Claude devolvió un JSON inesperado: %s", error)
        raise AssistantError("Claude devolvió un formato inesperado") from error

    if response.model != model:
        logger.warning("Respondió el modelo de respaldo: %s", response.model)

    u = response.usage
    # `or 0`: los campos del caché pueden venir en None si no se usó.
    tokens = {
        "input_tokens": u.input_tokens,
        "output_tokens": u.output_tokens,
        "cache_read_tokens": u.cache_read_input_tokens or 0,
        "cache_write_tokens": u.cache_creation_input_tokens or 0,
    }
    usage = Usage(
        model=response.model,
        # Con el respaldo, aproxima: cobra al precio del que respondió.
        cost_usd=cost(response.model, **tokens),
        **tokens,
    )
    return output, usage
