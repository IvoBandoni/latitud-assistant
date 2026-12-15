# tests/conftest.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES conftest.py Y QUÉ ES UNA FIXTURE?
# ═══════════════════════════════════════════════════════════════════
# Una FIXTURE es una función que prepara algo que los tests necesitan
# (≈ @BeforeEach, pero cada test pide solo lo que usa). Un test la pide
# poniendo su NOMBRE como parámetro:
#
#   def test_algo(fake_claude): ...   ← pytest ve el nombre y la inyecta
#
# Las que están en conftest.py quedan disponibles en todos los archivos de
# tests, sin importarlas.
# ═══════════════════════════════════════════════════════════════════

import json

import anthropic
import httpx2
import pytest


# ═══════════════════════════════════════════════════════════════════
# UN CLAUDE SIMULADO
# ═══════════════════════════════════════════════════════════════════
# Los tests NO llaman a la API real: serían lentos, costarían plata y
# fallarían sin internet. Reemplazamos solo la última capa, la que manda el
# pedido por la red. El resto del SDK corre de verdad, así que también
# probamos que armamos bien el pedido (≈ WireMock en Java).
# ═══════════════════════════════════════════════════════════════════
class FakeClaude:
    # __init__ es el constructor. Los campos se crean al asignarlos con self.
    def __init__(self) -> None:
        self.requests: list[dict] = []  # lo que nuestro código le mandó
        self.status = 200
        self.stop_reason = "end_turn"
        self.model = "claude-sonnet-5-5"  # el que dice la API que respondió
        self.usage = {"input_tokens": 1000, "output_tokens": 200}
        self.text = json.dumps(
            {"found": True, "answer": "Tocá el botón 🔗.", "sources": []}
        )
        self.client = anthropic.AsyncAnthropic(
            api_key="clave-de-mentira",
            max_retries=0,  # que los tests de error no esperen reintentos
            http_client=anthropic.DefaultAsyncHttpxClient(
                transport=httpx2.MockTransport(self._respond)
            ),
        )

    def _respond(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        if self.status != 200:
            error = {"type": "api_error", "message": "error simulado"}
            return httpx2.Response(self.status, json={"type": "error", "error": error})
        return httpx2.Response(
            200,
            json={
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": self.model,
                "stop_reason": self.stop_reason,
                "stop_sequence": None,
                # Un bloque de pensamiento antes del texto, como puede
                # pasar con la API real.
                "content": [
                    {"type": "thinking", "thinking": "", "signature": "x"},
                    {"type": "text", "text": self.text},
                ],
                "usage": self.usage,
            },
        )


@pytest.fixture
def fake_claude() -> FakeClaude:
    return FakeClaude()
