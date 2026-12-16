# tests/test_mcp_server.py
#
# Prueba el servidor MCP como lo usa Claude: con un cliente MCP de verdad,
# conectado EN MEMORIA (sin procesos ni stdin). Claude y la API de Latitud
# son simulados, así que no se gasta saldo ni hace falta internet.
#
# Como en test_api.py, no se repiten las pruebas de assistant.py ni de
# review_llm.py: se prueba lo propio de esta capa (el link, la API de
# Latitud, los errores que ve Claude).

import asyncio
import json

import httpx2
import pytest
from mcp import Client

from latitud_assistant.mcp_server import create_server

TOKEN = "Ab3_x9-KqLmZ"
LINK = f"https://app.latitudapp.com/share/{TOKEN}"

# Lo que devuelve GET /api/share/:token en la API Go, con campos de más.
SHARED_CLASS = {
    "class": {"id": 3, "name": "Independencia", "course_id": 1, "org_id": 1},
    "events": [
        {
            "id": 7,
            "name": "Revolución de Mayo",
            "date": "1810",
            "era": "modern",
            "type": "political",
            "description": "Se forma la Primera Junta en Buenos Aires.",
            "coordinates": [-58.37, -34.6],
            "source_url": "https://example.com/mayo",
            "image_url": "https://example.com/mayo.jpg",
        }
    ],
}


class FakeLatitud:
    """La API Go simulada: guarda las rutas pedidas y responde lo que digamos."""

    def __init__(self) -> None:
        self.paths: list[str] = []
        self.status = 200
        self.body: dict = SHARED_CLASS
        self.client = httpx2.AsyncClient(
            base_url="https://latitud.test",
            transport=httpx2.MockTransport(self._respond),
        )

    def _respond(self, request: httpx2.Request) -> httpx2.Response:
        self.paths.append(request.url.path)
        return httpx2.Response(self.status, json=self.body)


@pytest.fixture
def latitud() -> FakeLatitud:
    return FakeLatitud()


def call(fake_claude, latitud, tool, arguments):
    """Llama a una herramienta como lo haría Claude y devuelve el resultado."""
    server = create_server(lambda: fake_claude.client, latitud.client)

    # `async with` abre la conexión y la cierra al salir, aunque haya un
    # error (≈ try-with-resources de Java).
    async def run():
        async with Client(server) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def error_text(result) -> str:
    # El SDK le antepone "Error executing tool <nombre>: " a nuestro mensaje.
    assert result.is_error
    return result.content[0].text


def no_issues(fake_claude):
    fake_claude.text = json.dumps({"issues": []})


# ─────────────────────────────────────────────────────────────────────────────
# LAS HERRAMIENTAS
# ─────────────────────────────────────────────────────────────────────────────
def test_ofrece_las_dos_herramientas(fake_claude, latitud):
    server = create_server(lambda: fake_claude.client, latitud.client)

    async def run():
        async with Client(server) as client:
            return await client.list_tools()

    tools = {t.name: t for t in asyncio.run(run()).tools}
    assert set(tools) == {"buscar_ayuda", "revisar_clase"}
    # Claude decide cuándo usar cada una leyendo su descripción.
    assert "videos" in tools["buscar_ayuda"].description
    assert "link" in tools["revisar_clase"].input_schema["properties"]


# ─────────────────────────────────────────────────────────────────────────────
# buscar_ayuda
# ─────────────────────────────────────────────────────────────────────────────
def test_buscar_ayuda(fake_claude, latitud):
    result = call(fake_claude, latitud, "buscar_ayuda", {"pregunta": "¿Cómo comparto?"})
    assert not result.is_error
    assert result.structured_content["answer"] == "Tocá el botón 🔗."
    [request] = fake_claude.requests
    assert request["messages"][0]["content"] == "¿Cómo comparto?"


def test_buscar_ayuda_rechaza_preguntas_largas_sin_gastar(fake_claude, latitud):
    result = call(fake_claude, latitud, "buscar_ayuda", {"pregunta": "a" * 501})
    assert result.is_error
    assert fake_claude.requests == []


def test_buscar_ayuda_no_muestra_el_error_interno(fake_claude, latitud):
    fake_claude.status = 401
    result = call(fake_claude, latitud, "buscar_ayuda", {"pregunta": "hola"})
    assert "El asistente no está disponible" in error_text(result)
    assert "simulado" not in error_text(result)


# ─────────────────────────────────────────────────────────────────────────────
# revisar_clase
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "link",
    [
        LINK,
        f"  {LINK}?ref=whatsapp  ",  # con espacios y parámetros de más
        TOKEN,  # el token solo
        f"https://otro-sitio.com/share/{TOKEN}",  # se usa solo el token
    ],
)
def test_revisar_clase_por_link(fake_claude, latitud, link):
    no_issues(fake_claude)
    result = call(fake_claude, latitud, "revisar_clase", {"link": link})
    assert not result.is_error
    # El pedido va SIEMPRE a nuestra API, sea cual sea el sitio del link.
    assert latitud.paths == [f"/api/share/{TOKEN}"]
    content = fake_claude.requests[0]["messages"][0]["content"]
    assert "<clase>Independencia</clase>" in content
    assert "Primera Junta" in content


def test_revisar_clase_el_nombre_dado_gana_al_de_la_api(fake_claude, latitud):
    no_issues(fake_claude)
    call(fake_claude, latitud, "revisar_clase", {"link": LINK, "nombre_clase": "Mayo"})
    assert "<clase>Mayo</clase>" in fake_claude.requests[0]["messages"][0]["content"]


def test_revisar_clase_por_eventos(fake_claude, latitud):
    no_issues(fake_claude)
    event = {**SHARED_CLASS["events"][0], "era": "ancient"}
    result = call(
        fake_claude,
        latitud,
        "revisar_clase",
        {"eventos": [event], "nombre_clase": "Independencia"},
    )
    assert latitud.paths == []  # sin link, no hace falta la API de Latitud
    [issue] = result.structured_content["issues"]
    assert issue["code"] == "era_mismatch"
    assert result.structured_content["usage"]["cost_usd"] > 0


@pytest.mark.parametrize(
    "arguments",
    [
        {},  # ninguno
        {"link": LINK, "eventos": SHARED_CLASS["events"]},  # los dos
    ],
)
def test_revisar_clase_pide_link_o_eventos(fake_claude, latitud, arguments):
    result = call(fake_claude, latitud, "revisar_clase", arguments)
    assert "uno de los dos" in error_text(result)
    assert fake_claude.requests == []


def test_revisar_clase_link_irreconocible(fake_claude, latitud):
    result = call(fake_claude, latitud, "revisar_clase", {"link": "mi clase de mayo"})
    assert "No reconozco el link" in error_text(result)
    assert latitud.paths == []


def test_revisar_clase_link_vencido(fake_claude, latitud):
    latitud.status = 404
    latitud.body = {"error": "Enlace no encontrado o expirado"}
    result = call(fake_claude, latitud, "revisar_clase", {"link": LINK})
    assert "No encontré esa clase" in error_text(result)
    assert fake_claude.requests == []


def test_revisar_clase_latitud_caida(fake_claude, latitud):
    latitud.status = 502
    result = call(fake_claude, latitud, "revisar_clase", {"link": LINK})
    assert "Latitud no respondió bien" in error_text(result)


def test_revisar_clase_sin_eventos(fake_claude, latitud):
    # La API Go manda null cuando la clase no tiene eventos.
    latitud.body = {**SHARED_CLASS, "events": None}
    result = call(fake_claude, latitud, "revisar_clase", {"link": LINK})
    assert "La clase no tiene eventos." in error_text(result)
    assert fake_claude.requests == []


def test_revisar_clase_no_muestra_el_error_interno(fake_claude, latitud):
    fake_claude.status = 500
    result = call(fake_claude, latitud, "revisar_clase", {"link": LINK})
    assert "El asistente no está disponible" in error_text(result)
    assert "simulado" not in error_text(result)
