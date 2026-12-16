# src/latitud_assistant/mcp_server.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES UN SERVIDOR MCP?
# ═══════════════════════════════════════════════════════════════════
# MCP (Model Context Protocol) es un protocolo para darle HERRAMIENTAS a un
# asistente como Claude Desktop o Claude Code. El servidor dice "tengo estas
# funciones, con estos parámetros", y cuando el usuario pide algo que encaja,
# Claude decide llamarlas y usa lo que devuelven en su respuesta.
#
# Es lo mismo que api.py, pero para otro "cliente": api.py atiende pedidos
# HTTP de un programa; este servidor atiende a un asistente. Por eso las dos
# capas son finitas y la lógica sigue en assistant.py y review_llm.py.
#
# El SDK oficial arma todo a partir de las funciones: el nombre, el docstring
# (que Claude lee para decidir CUÁNDO usar cada una) y los type hints (que
# se convierten en el esquema de los parámetros). Igual que FastAPI.
#
# Para probarlo a mano:
#   latitud-mcp      → queda esperando mensajes por stdin (ver main())
# ═══════════════════════════════════════════════════════════════════

"""Servidor MCP de Latitud: ayuda de soporte y revisión de clases."""

import logging
import os
import re
from collections.abc import Callable
from functools import lru_cache
from typing import Annotated

import httpx2
from anthropic import AsyncAnthropic
from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field, ValidationError

from latitud_assistant.assistant import Answer, ask
from latitud_assistant.claude import AssistantError
from latitud_assistant.models import Event
from latitud_assistant.review_llm import ClassReview, review_class_llm

logger = logging.getLogger(__name__)

# La API Go de Latitud en producción. Se puede cambiar con una variable de
# entorno para apuntar a una copia local (http://localhost:8080).
DEFAULT_LATITUD_API_URL = "https://chronosmap-production-66c6.up.railway.app"

UNAVAILABLE = "El asistente no está disponible en este momento."

# ═══════════════════════════════════════════════════════════════════
# ¿CÓMO SE SACA EL TOKEN DEL LINK?
# ═══════════════════════════════════════════════════════════════════
# El link para compartir es https://app.latitudapp.com/share/Ab3_x9-KqLmZ.
# La expresión regular busca "/share/" seguido de letras, números, _ y -
# (el alfabeto del token que genera la API Go). Los paréntesis CAPTURAN esa
# parte, que después se lee con match.group(1).
#
# También se acepta el token solo, sin link.
#
# Del link solo se usa el token: el pedido siempre va a NUESTRA API, nunca a
# la dirección que vino en el link. Si no, alguien podría pasar un link a
# cualquier servidor y hacer que este programa lo visite.
# ═══════════════════════════════════════════════════════════════════
_SHARE_LINK = re.compile(r"/share/([A-Za-z0-9_-]+)")
_TOKEN = re.compile(r"[A-Za-z0-9_-]+")

INSTRUCTIONS = """\
Herramientas de Latitud, un atlas histórico interactivo para docentes.
- buscar_ayuda: preguntas sobre cómo usar la aplicación. Devuelve enlaces al
  momento exacto de los videos tutoriales: mostralos al usuario.
- revisar_clase: revisa una clase (link para compartir o lista de eventos) y
  devuelve observaciones. Las de `issues` son de reglas fijas y seguras; las
  de `content_issues` son de un modelo y conviene presentarlas como
  sugerencias para que el docente verifique."""


def _share_token(link: str) -> str:
    """Saca el token de un link para compartir, o tira ToolError."""
    link = link.strip()
    if match := _SHARE_LINK.search(link):
        return match.group(1)
    # fullmatch exige que TODO el texto cumpla, no solo una parte.
    if _TOKEN.fullmatch(link):
        return link
    raise ToolError(
        "No reconozco el link. Tiene que ser el link para compartir de la "
        "clase: https://app.latitudapp.com/share/..."
    )


# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ UNA FUNCIÓN QUE ARMA EL SERVIDOR?
# ═══════════════════════════════════════════════════════════════════
# Las herramientas necesitan dos clientes: el de Claude y el HTTP para la API
# de Latitud. Si los creáramos adentro, los tests llamarían a servicios
# reales. Recibiéndolos por parámetro (inyección de dependencias, como en
# ask()), los tests pasan unos simulados.
#
# Las funciones definidas DENTRO de create_server ven sus parámetros aunque
# create_server ya haya terminado: eso es un CLOSURE (≈ una lambda de Java
# que captura variables del método que la creó).
#
# `claude` es una FUNCIÓN que devuelve el cliente, no el cliente: así se
# crea recién cuando alguien usa una herramienta que lo necesita.
# ═══════════════════════════════════════════════════════════════════
def create_server(
    claude: Callable[[], AsyncAnthropic],
    latitud: httpx2.AsyncClient,
) -> MCPServer:
    server = MCPServer("latitud", instructions=INSTRUCTIONS)

    async def fetch_class(link: str) -> tuple[str, list[Event]]:
        """Lee una clase compartida de la API de Latitud: (nombre, eventos)."""
        token = _share_token(link)
        try:
            response = await latitud.get(f"/api/share/{token}")
        except httpx2.HTTPError as error:
            logger.error("No se pudo llamar a la API de Latitud: %s", error)
            raise ToolError("No pude conectarme con Latitud.") from error
        if response.status_code == 404:
            raise ToolError(
                "No encontré esa clase: el link no existe o el docente dejó de "
                "compartirla."
            )
        if response.status_code != 200:
            logger.error("La API de Latitud respondió %s", response.status_code)
            raise ToolError("Latitud no respondió bien. Probá de nuevo más tarde.")
        data = response.json()
        try:
            # La API Go devuelve null (no []) si la clase no tiene eventos.
            events = [Event.model_validate(e) for e in data.get("events") or []]
        except ValidationError as error:
            logger.error("Evento con un formato inesperado: %s", error)
            raise ToolError("La clase tiene datos que no puedo leer.") from error
        return data["class"]["name"], events

    # ── Herramientas ────────────────────────────────────────────────
    # Annotated[tipo, Field(...)] agrega la descripción y las reglas de cada
    # parámetro al esquema que lee Claude (≈ @Schema(description=...)).
    @server.tool()
    async def buscar_ayuda(
        pregunta: Annotated[
            str,
            Field(
                min_length=1,
                max_length=500,
                description="La pregunta del usuario, tal como la hizo.",
            ),
        ],
    ) -> Answer:
        """Responde cómo usar Latitud (crear cursos, clases y eventos,
        compartir, planes...) con las guías de los videos tutoriales.

        Devuelve la respuesta, si la encontró, y enlaces al momento exacto de
        cada video que lo muestra. No responde preguntas de historia."""
        try:
            return await ask(claude(), pregunta)
        except AssistantError as error:
            raise ToolError(UNAVAILABLE) from error

    @server.tool()
    async def revisar_clase(
        link: Annotated[
            str | None,
            Field(
                description=(
                    "El link para compartir de la clase "
                    "(https://app.latitudapp.com/share/...)."
                )
            ),
        ] = None,
        eventos: Annotated[
            list[Event] | None,
            Field(
                description="Los eventos de la clase, si no hay link.",
                max_length=500,
            ),
        ] = None,
        nombre_clase: Annotated[
            str | None,
            Field(
                description="El tema de la clase, si se pasan los eventos.",
                max_length=200,
            ),
        ] = None,
    ) -> ClassReview:
        """Revisa una clase de Latitud antes de mostrársela a los alumnos.

        Recibe el link para compartir de la clase o sus eventos (uno de los
        dos). Devuelve:
        - issues: problemas seguros, de reglas fijas (era que no coincide con
          la fecha, campos vacíos, nombres repetidos).
        - content_issues: posibles problemas de contenido que encontró un
          modelo (datos dudosos, fechas que no coinciden, textos confusos,
          temas que faltan), cada uno con la cita de la descripción.
        Tiene un costo de API: no la llames varias veces por la misma clase."""
        # `is None` y no `not`: una lista vacía de eventos es un error del
        # usuario, no "no pasó eventos".
        if (link is None) == (eventos is None):
            raise ToolError("Pasá el link de la clase o sus eventos (uno de los dos).")
        if link is not None:
            name, events = await fetch_class(link)
            nombre_clase = nombre_clase or name
        else:
            events = eventos
        try:
            return await review_class_llm(claude(), events, nombre_clase)
        except ValueError as error:
            # La clase vacía o demasiado grande: el mensaje ya es para el docente.
            raise ToolError(str(error)) from error
        except AssistantError as error:
            raise ToolError(UNAVAILABLE) from error

    return server


# ─────────────────────────────────────────────────────────────────────────────
# ARRANQUE
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES EL TRANSPORTE stdio?
# ═══════════════════════════════════════════════════════════════════
# Claude Desktop o Claude Code ejecutan `latitud-mcp` como un proceso hijo y
# hablan con él por la entrada y la salida estándar: cada mensaje es una
# línea de JSON. No hay puertos ni red.
#
# ⚠ Por eso este programa NUNCA debe escribir en stdout con print(): se
# mezclaría con los mensajes y rompería el protocolo. Los logs van a
# stderr, que es adonde los manda logging por defecto.
# ═══════════════════════════════════════════════════════════════════
def main() -> None:
    logging.basicConfig(level=logging.INFO)

    # Lee el .env del proyecto (ANTHROPIC_API_KEY, LATITUD_API_URL). Lo busca
    # desde la carpeta de ESTE archivo hacia arriba, así lo encuentra aunque
    # Claude arranque el servidor desde otra carpeta. No pisa las variables
    # que ya existan: lo que venga en la config del cliente MCP gana.
    load_dotenv()

    # Un solo cliente de Claude, creado la primera vez que se usa (ver
    # get_client en api.py). El SDK toma la clave de ANTHROPIC_API_KEY.
    # 90 segundos: revisar una clase grande puede tardar.
    @lru_cache
    def claude() -> AsyncAnthropic:
        return AsyncAnthropic(timeout=90.0)

    latitud = httpx2.AsyncClient(
        base_url=os.environ.get("LATITUD_API_URL", DEFAULT_LATITUD_API_URL),
        timeout=15.0,
    )
    create_server(claude, latitud).run("stdio")


# Solo se ejecuta si se corre este archivo directamente
# (python -m latitud_assistant.mcp_server), no al importarlo.
if __name__ == "__main__":
    main()
