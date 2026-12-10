# src/latitud_assistant/assistant.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ PASA CUANDO LE PREGUNTAMOS ALGO A CLAUDE?
# ═══════════════════════════════════════════════════════════════════
# Es un pedido HTTP a la API de Anthropic. Mandamos:
#   model       → qué modelo responde
#   system      → las instrucciones: quién es y qué reglas sigue
#   messages    → la conversación (acá, una sola pregunta)
#   max_tokens  → el máximo que puede generar (es nuestro tope de gasto)
#
# Un TOKEN es un pedacito de texto, más o menos 3 o 4 letras. Se cobra por
# tokens: los que mandamos (entrada) y los que genera (salida, más caros).
#
# Claude no recuerda nada entre pedidos: cada pregunta empieza de cero y
# solo sabe lo que va en ese pedido.
# ═══════════════════════════════════════════════════════════════════

"""Preguntas de soporte sobre Latitud respondidas por Claude."""

import logging
from dataclasses import dataclass

import anthropic
from pydantic import BaseModel, ConfigDict, ValidationError

from latitud_assistant.knowledge import LATITUD_GUIDE

# Un logger por módulo. __name__ es el nombre del módulo, así cada línea del
# log dice de dónde salió (≈ LoggerFactory.getLogger(Assistant.class)).
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURACIÓN DEL MODELO
# ─────────────────────────────────────────────────────────────────────────────
# Haiku es el modelo más barato. En la semana 6 las evaluaciones van a decir
# si responde bien o si conviene pagar uno más grande.
MODEL = "claude-haiku-5-5"

# Precio en USD por MILLÓN de tokens. Van junto al modelo porque cambian
# juntos: https://platform.claude.com/docs/en/about-claude/pricing
# (el guion bajo en 1_000_000 es solo para leer mejor el número, como en Java)
INPUT_PRICE = 0.10 / 1_000_000
OUTPUT_PRICE = 0.50 / 1_000_000

# El modelo a veces "piensa" antes de contestar, y eso también cuenta acá.
# Con 2000 sobra lugar, y una respuesta nunca genera más de USD 0,001.
MAX_TOKENS = 2000

# Un f-string de varias líneas: {LATITUD_GUIDE} se reemplaza por la guía.
SYSTEM_PROMPT = f"""\
Sos el asistente de soporte de Latitud. Ayudás a docentes a usar la aplicación.

Reglas:
- Respondé solo con la información de la guía de abajo. No inventes botones,
  pantallas ni funciones.
- Si la guía no alcanza para responder, poné found en false y decí en una
  frase que no tenés esa información.
- Si preguntan algo que no es sobre cómo usar Latitud, también poné found en
  false y aclará que solo ayudás con el uso de la aplicación.
- Escribí en español rioplatense, claro y breve, sin formato Markdown.

<guia>
{LATITUD_GUIDE}</guia>"""


# ─────────────────────────────────────────────────────────────────────────────
# TIPOS
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES LA SALIDA ESTRUCTURADA?
# ═══════════════════════════════════════════════════════════════════
# Un LLM devuelve texto libre, y un programa necesita datos. Le mandamos el
# ESQUEMA de este modelo (sus campos y tipos) y la API obliga a Claude a
# contestar con un JSON que lo cumple: {"found": true, "answer": "..."}
#
# `found` nos sirve mucho: las preguntas con found=false nos dicen qué falta
# en las guías.
# ═══════════════════════════════════════════════════════════════════
class _ClaudeOutput(BaseModel):
    # extra="forbid": no se aceptan campos de más. La API lo exige.
    model_config = ConfigDict(extra="forbid")

    found: bool
    answer: str


@dataclass(frozen=True)
class Answer:
    """Respuesta del asistente, con lo que costó."""

    answer: str
    found: bool  # False = la guía no tenía la información
    input_tokens: int
    output_tokens: int
    cost_usd: float


# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ UNA EXCEPCIÓN PROPIA?
# ═══════════════════════════════════════════════════════════════════
# Pueden fallar muchas cosas: sin saldo, clave inválida, sin internet,
# respuesta cortada... A quien llama a ask() le alcanza con saber "no se
# pudo responder". Así api.py no necesita conocer los errores de Anthropic.
#
# Crear una excepción es heredar de Exception. Con el docstring alcanza: no
# necesita más código adentro.
#
# En Python no hay checked exceptions: ninguna función declara `throws`.
# ═══════════════════════════════════════════════════════════════════
class AssistantError(Exception):
    """El asistente no pudo responder."""


# ─────────────────────────────────────────────────────────────────────────────
# PREGUNTAR
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ SON async Y await?
# ═══════════════════════════════════════════════════════════════════
# Claude tarda unos segundos en contestar, y en ese tiempo nuestro
# programa no tiene nada que hacer: solo espera.
#
#   async def  → esta función puede pausarse en el medio
#   await      → "pausá acá hasta que llegue la respuesta; mientras tanto,
#                 atendé otros pedidos"
#
# Así un solo hilo atiende a muchos docentes a la vez. Se parece a los
# virtual threads de Java 21 o a las goroutines de Go, pero las pausas hay
# que marcarlas a mano con `await`.
#
# ⚠ Llamar a una función async sin await NO la ejecuta: devuelve una
# "corrutina" pendiente. Es el error más común al empezar.
# ═══════════════════════════════════════════════════════════════════
async def ask(client: anthropic.AsyncAnthropic, question: str) -> Answer:
    """Responde una pregunta de soporte. Tira AssistantError si no puede."""
    # El cliente llega como PARÁMETRO en vez de crearse acá (inyección de
    # dependencias): en los tests pasamos uno simulado, que no gasta saldo.
    try:
        response = await client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": question}],
            output_config={
                "effort": "low",  # pensar poco: son preguntas simples
                "format": {
                    "type": "json_schema",
                    "schema": _ClaudeOutput.model_json_schema(),
                },
            },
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
    # "max_tokens" el JSON quedó cortado, y con "refusal" el modelo se negó.
    if response.stop_reason != "end_turn":
        logger.error("Respuesta incompleta: stop_reason=%s", response.stop_reason)
        raise AssistantError("Claude no completó la respuesta")

    # `content` es una lista de bloques: puede haber uno de "pensamiento"
    # antes del texto, así que no sirve tomar content[0] a ciegas.
    text = "".join(block.text for block in response.content if block.type == "text")
    try:
        output = _ClaudeOutput.model_validate_json(text)
    except ValidationError as error:
        logger.error("Claude devolvió un JSON inesperado: %s", error)
        raise AssistantError("Claude devolvió un formato inesperado") from error

    usage = response.usage
    return Answer(
        answer=output.answer,
        found=output.found,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cost_usd=usage.input_tokens * INPUT_PRICE + usage.output_tokens * OUTPUT_PRICE,
    )
