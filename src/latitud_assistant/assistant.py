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
from dataclasses import asdict, dataclass

import anthropic
from pydantic import BaseModel, ConfigDict

# AssistantError no se usa acá, pero api.py y los tests lo importan desde
# este módulo: quien llama a ask() no tiene por qué saber de claude.py.
# El comentario noqa del final le avisa a ruff que ese import "sin usar" es a
# propósito.
from latitud_assistant.claude import MODEL, AssistantError, call_structured  # noqa: F401
from latitud_assistant.guides import Guide, Step, load_guides
from latitud_assistant.knowledge import LATITUD_GUIDE

# Un logger por módulo. __name__ es el nombre del módulo, así cada línea del
# log dice de dónde salió (≈ LoggerFactory.getLogger(Assistant.class)).
logger = logging.getLogger(__name__)

# Las guías de los videos se leen UNA vez, al importar el módulo. Si una
# tiene mal el formato, el programa no arranca: mejor enterarse ahí que
# con un docente esperando.
GUIDES = load_guides()

# ─────────────────────────────────────────────────────────────────────────────
# LÍMITES
# ─────────────────────────────────────────────────────────────────────────────
# (El modelo, sus precios y el costo están en claude.py.)
#
# El modelo a veces "piensa" antes de contestar, y eso también cuenta acá.
# Con 2000 sobra lugar, y una respuesta nunca genera más de USD 0,02.
MAX_TOKENS = 2000

# Como mucho, cuántos momentos de video se devuelven por respuesta.
MAX_SOURCES = 3


# ═══════════════════════════════════════════════════════════════════
# ¿CÓMO VE CLAUDE LOS VIDEOS?
# ═══════════════════════════════════════════════════════════════════
# Claude no mira los videos: lee las guías que escribimos, con el segundo
# de cada paso entre corchetes:
#
#   <video id="8B7ncZ3Wa2w" titulo="Cómo crear tu primer curso...">
#   [5] En el panel, tocar el botón "+" de la fila de cursos...
#   </video>
#
# Le damos el segundo ya calculado (5, no 0:05) para que lo copie tal cual
# en la cita, sin tener que hacer cuentas.
#
# Son cinco guías cortas (unos mil tokens en total), así que van TODAS en
# cada pedido. Cuando sean muchas más, convendrá mandar solo las que tengan
# que ver con la pregunta: eso es RAG, y queda para la semana 5.
# ═══════════════════════════════════════════════════════════════════
def _render_guide(guide: Guide) -> str:
    # "\n".join(lista) pega los textos con un salto de línea en el medio
    # (≈ String.join("\n", lista)).
    steps = "\n".join(f"[{step.seconds}] {step.text}" for step in guide.steps)
    return f'<video id="{guide.video_id}" titulo="{guide.title}">\n{steps}\n</video>'


VIDEOS = "\n\n".join(_render_guide(guide) for guide in GUIDES)

# Un f-string de varias líneas: cada {...} se reemplaza por su valor.
SYSTEM_PROMPT = f"""\
Sos el asistente de soporte de Latitud. Ayudás a docentes a usar la aplicación.

Reglas:
- Respondé solo con la información de la guía y de los videos de abajo. No
  inventes botones, pantallas ni funciones.
- Si no alcanza para responder, poné found en false y decí en una frase que
  no tenés esa información.
- Si preguntan algo que no es sobre cómo usar Latitud, también poné found en
  false y aclará que solo ayudás con el uso de la aplicación. Si es una
  pregunta de historia (qué pasó, cuándo, quién), no la respondas, pero
  ofrecé explicarle cómo cargar ese tema en el mapa como evento.
- Preguntar cómo encontrar, buscar o cargar un lugar o un hecho en el mapa
  SÍ es una pregunta sobre la aplicación, aunque nombre un hecho histórico:
  respondela con los pasos.
- Escribí en español rioplatense, claro y breve, sin formato Markdown.
- Si la guía y un video no coinciden, hacé caso a la guía: algunos videos son
  de una versión anterior de la aplicación.

Videos:
- En sources poné los momentos de los videos que muestran lo que explicás,
  como mucho {MAX_SOURCES}: el id del video y el número entre corchetes del
  paso, copiados tal cual.
- Si ningún video muestra lo que explicás, dejá sources vacía. No pongas
  enlaces en el texto de answer: los arma el sistema a partir de sources.

<guia>
{LATITUD_GUIDE}</guia>

<videos>
{VIDEOS}
</videos>"""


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
#
# Un modelo puede tener adentro una lista de otro modelo. Pydantic arma el
# esquema con una referencia ($ref) al modelo de adentro, y la API la
# entiende. extra="forbid" va en LOS DOS: la API exige que ningún objeto del
# esquema acepte campos de más.
# ═══════════════════════════════════════════════════════════════════
class _ClaudeSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    video_id: str
    seconds: int


class _ClaudeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    answer: str
    sources: list[_ClaudeSource]


@dataclass(frozen=True)
class Source:
    """Un momento de un video que muestra lo que explica la respuesta."""

    video_id: str
    title: str  # el título del video
    step: str  # lo que se ve en ese momento
    url: str  # el enlace que abre el video en ese segundo


@dataclass(frozen=True)
class Answer:
    """Respuesta del asistente, con lo que costó."""

    answer: str
    found: bool  # False = la guía no tenía la información
    sources: tuple[Source, ...]
    model: str  # el que respondió de verdad (lo dice la API, no nuestra config)
    input_tokens: int  # los que NO salieron del caché
    output_tokens: int
    cache_read_tokens: int  # el prompt fijo, leído del caché
    cache_write_tokens: int  # el prompt fijo, guardado en el caché
    cost_usd: float


# ─────────────────────────────────────────────────────────────────────────────
# CITAS
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ NO CONFIAMOS EN LAS CITAS DE CLAUDE?
# ═══════════════════════════════════════════════════════════════════
# La salida estructurada garantiza la FORMA (un texto y un número), no que
# el video exista ni que ese segundo sea el de un paso. Un modelo puede
# equivocarse en un dígito, y un enlace que abre otro momento del video es
# peor que no mandar ninguno.
#
# Por eso cada cita se busca en las guías: solo pasan las que coinciden
# EXACTAMENTE con un paso. El enlace lo arma guide.url(), nunca el modelo.
#
# Una cita mala se descarta y queda en el log, pero NO hace fallar la
# respuesta: el texto puede estar bien aunque la cita no.
# ═══════════════════════════════════════════════════════════════════

# Un diccionario cuya clave es una TUPLA (video, segundo). Las tuplas sirven
# de clave porque no se pueden modificar (en Java habría que escribir un
# record con equals y hashCode).
#
# Dos pasos pueden compartir segundo (varios datos de una misma pantalla). El
# enlace es el mismo, y nos quedamos con el PRIMERO: setdefault() solo guarda
# si la clave todavía no está (≈ Map.putIfAbsent).
_STEPS: dict[tuple[str, int], tuple[Guide, Step]] = {}
for _guide in GUIDES:
    for _step in _guide.steps:
        _STEPS.setdefault((_guide.video_id, _step.seconds), (_guide, _step))


def _resolve_sources(cited: list[_ClaudeSource]) -> tuple[Source, ...]:
    """Convierte las citas de Claude en enlaces, descartando las inválidas."""
    sources: list[Source] = []
    seen: set[tuple[str, int]] = set()
    for source in cited:
        key = (source.video_id, source.seconds)
        if key in seen:
            continue  # la misma cita dos veces
        seen.add(key)
        # .get() devuelve None si la clave no está (≈ Map.get en Java).
        if (found := _STEPS.get(key)) is None:
            logger.warning("Cita a un paso que no existe: %s en %ss", *key)
            continue
        guide, step = found
        sources.append(
            Source(
                video_id=guide.video_id,
                title=guide.title,
                step=step.text,
                url=guide.url(step),
            )
        )
    # [:n] se queda con los primeros n (≈ subList(0, n), sin fallar si hay menos).
    return tuple(sources[:MAX_SOURCES])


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
async def ask(
    client: anthropic.AsyncAnthropic, question: str, model: str = MODEL
) -> Answer:
    """Responde una pregunta de soporte. Tira AssistantError si no puede."""
    # El cliente llega como PARÁMETRO en vez de crearse acá (inyección de
    # dependencias): en los tests pasamos uno simulado, que no gasta saldo.
    # `model` también: la API usa siempre MODEL, y las evals lo cambian para
    # comparar modelos sin tocar este archivo.
    # El prompt (reglas + guía + videos, ~5300 tokens) es igual en todas las
    # preguntas: va con caché (ver claude.py). Conviene desde que dos
    # preguntas caen dentro de los 5 minutos.
    output, usage = await call_structured(
        client,
        system=SYSTEM_PROMPT,
        user=question,
        output_type=_ClaudeOutput,
        model=model,
        max_tokens=MAX_TOKENS,
        effort="low",  # pensar poco: son preguntas simples
        cache=True,
    )
    return Answer(
        answer=output.answer,
        found=output.found,
        # Si no encontró la respuesta, un video no puede mostrarla.
        sources=_resolve_sources(output.sources) if output.found else (),
        # asdict() convierte el dataclass en diccionario, y ** lo desarma en
        # model=..., input_tokens=..., cost_usd=...
        **asdict(usage),
    )
