# src/latitud_assistant/api.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES FASTAPI?
# ═══════════════════════════════════════════════════════════════════
# Un framework para crear APIs HTTP. Ocupa el lugar de Spring Boot en
# Java o de Gin en el backend Go de Latitud. A partir de los type hints
# de cada función hace solo tres cosas:
#   1. Convierte el JSON que llega en objetos, y los valida (Pydantic).
#   2. Convierte lo que devolvés en JSON.
#   3. Genera documentación interactiva en /docs.
#
# Para levantarlo:
#   uvicorn latitud_assistant.api:app --reload
#           └── módulo ──────────┘ └ variable
#
# uvicorn es el SERVIDOR que escucha los pedidos (≈ el Tomcat que Spring
# Boot trae adentro). --reload lo reinicia cada vez que guardás un archivo:
# sirve para desarrollar, no para producción.
# ═══════════════════════════════════════════════════════════════════

"""API HTTP de Latitud Assistant."""

from fastapi import FastAPI
from pydantic import BaseModel, Field

from latitud_assistant.models import Event
from latitud_assistant.review import Issue, review_class

# La aplicación. Las rutas se registran sobre este objeto
# (≈ router := gin.Default() en Go).
app = FastAPI(title="Latitud Assistant", version="0.1.0")


# ─────────────────────────────────────────────────────────────────────────────
# ENTRADA Y SALIDA
# ─────────────────────────────────────────────────────────────────────────────
# Un modelo para lo que entra y otro para lo que sale (DTOs, como
# EventResponse en el backend Go).
class ReviewRequest(BaseModel):
    """Los eventos de la clase que se quiere revisar."""

    # Field() agrega reglas además del tipo (≈ @Size(min=1, max=500)).
    # El máximo evita que alguien mande un millón de eventos de una vez.
    events: list[Event] = Field(min_length=1, max_length=500)


class ReviewResponse(BaseModel):
    """Las observaciones encontradas (lista vacía si está todo bien)."""

    # Devolvemos {"issues": [...]} y no la lista suelta: así más adelante
    # se pueden sumar campos sin romper a quien ya usa la API.
    issues: list[Issue]


# ─────────────────────────────────────────────────────────────────────────────
# RUTAS
# ─────────────────────────────────────────────────────────────────────────────
# @app.get("/health") es un DECORADOR (ver eras.py): registra la función de
# abajo como respuesta a GET /health. En Spring sería @GetMapping("/health").
@app.get("/health")
def health() -> dict[str, str]:
    """Indica que el servidor está vivo. Lo va a consultar Railway."""
    # Un diccionario se convierte solo en JSON: {"status": "ok"}
    return {"status": "ok"}


# ═══════════════════════════════════════════════════════════════════
# ¿CÓMO SABE FASTAPI QUÉ HACER CON `request`?
# ═══════════════════════════════════════════════════════════════════
# Por el type hint. Como ReviewRequest es un modelo de Pydantic, entiende
# que viene en el BODY (≈ @Valid @RequestBody en Spring).
#
# Si el JSON no cumple, responde 422 con el detalle y ESTA FUNCIÓN NI SE
# EJECUTA. Por eso no hay ningún `if` validando: cuando llegamos acá, los
# datos ya son correctos.
#
# La lógica sigue en review.py y la ruta solo la llama. Así se puede probar
# sin HTTP y reutilizar desde el servidor MCP en la semana 7.
# ═══════════════════════════════════════════════════════════════════
@app.post("/review")
def review(request: ReviewRequest) -> ReviewResponse:
    """Revisa una clase con reglas fijas. No usa el LLM: no tiene costo."""
    return ReviewResponse(issues=review_class(request.events))
