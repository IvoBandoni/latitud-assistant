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

import logging
import os
from functools import lru_cache
from typing import Annotated

from anthropic import AsyncAnthropic
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from latitud_assistant.assistant import Answer, AssistantError, ask
from latitud_assistant.auth import DailyQuota, User, current_user, get_quota
from latitud_assistant.models import Event
from latitud_assistant.review import Issue, review_class
from latitud_assistant.review_llm import MAX_EVENTS, ClassReview, review_class_llm

logger = logging.getLogger(__name__)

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


class ContentReviewRequest(BaseModel):
    """La clase que se quiere revisar con Claude."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # Menos eventos que en /review: cada uno es texto que Claude lee y cobra.
    events: list[Event] = Field(min_length=1, max_length=MAX_EVENTS)
    # El nombre de la clase ayuda a ver qué temas faltan. Es opcional porque
    # quien manda solo los eventos puede no tenerlo.
    class_name: str | None = Field(default=None, max_length=200)


class AskRequest(BaseModel):
    """Una pregunta sobre cómo usar Latitud."""

    # Saca los espacios de los extremos ANTES de validar: "   " cuenta como
    # vacío y se rechaza.
    model_config = ConfigDict(str_strip_whitespace=True)

    # El máximo también cuida el gasto: pagamos por cada token que entra.
    question: str = Field(min_length=1, max_length=500)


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


# ─────────────────────────────────────────────────────────────────────────────
# PREGUNTAS A CLAUDE
# ─────────────────────────────────────────────────────────────────────────────
UNAVAILABLE = "El asistente no está disponible en este momento."


# @lru_cache guarda el resultado de la primera llamada y devuelve siempre el
# mismo: un solo cliente para toda la aplicación (≈ un @Bean singleton).
#
# No le pasamos la clave: el SDK la lee solo de la variable de entorno
# ANTHROPIC_API_KEY. Así nunca aparece escrita en el código.
#
# os.environ es un diccionario con las variables de entorno (≈ System.getenv).
# .get() devuelve None si la clave no está; con [] tiraría KeyError.
@lru_cache
def get_client() -> AsyncAnthropic:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        logger.error("Falta ANTHROPIC_API_KEY (ver .env.example)")
        raise HTTPException(status_code=503, detail=UNAVAILABLE)
    # Si en 30 segundos no contestó, cortamos (por defecto son 10 minutos).
    return AsyncAnthropic(timeout=30.0)


# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ HACE Depends?
# ═══════════════════════════════════════════════════════════════════
# Es la INYECCIÓN DE DEPENDENCIAS de FastAPI (≈ @Autowired). Antes de
# ejecutar la ruta, llama a get_client() y nos pasa el resultado. En los
# tests se reemplaza por el Claude simulado.
#
# Annotated[Tipo, extra] = "es de este Tipo, y además tené en cuenta esto".
#
# Esta ruta GASTA SALDO, así que también inyecta al usuario (current_user
# verifica el token de Latitud, ver auth.py) y su cupo del día. FastAPI
# resuelve las dependencias ANTES de entrar: sin token válido, responde 401
# y ni se llega a llamar a Claude.
# ═══════════════════════════════════════════════════════════════════
@app.post("/ask")
async def ask_question(
    request: AskRequest,
    # El orden importa: FastAPI resuelve las dependencias de arriba hacia
    # abajo. Primero el login, así quien no tiene sesión recibe 401 aunque
    # el servicio tenga otro problema.
    user: Annotated[User, Depends(current_user)],
    quota: Annotated[DailyQuota, Depends(get_quota)],
    client: Annotated[AsyncAnthropic, Depends(get_client)],
) -> Answer:
    """Responde una pregunta de soporte sobre Latitud usando Claude."""
    quota.take(user.id)
    try:
        return await ask(client, request.question)
    except AssistantError as error:
        # Si Claude falló, el docente no recibió nada: le devolvemos la consulta.
        quota.give_back(user.id)
        # 503 = "el servicio no está disponible ahora". El motivo real (sin
        # saldo, clave inválida...) queda en el log del servidor: a quien
        # pregunta no le sirve, y no conviene mostrarlo hacia afuera.
        raise HTTPException(status_code=503, detail=UNAVAILABLE) from error


# ─────────────────────────────────────────────────────────────────────────────
# REVISIÓN CON CLAUDE
# ─────────────────────────────────────────────────────────────────────────────
# Una ruta aparte y no un parámetro de /review (?llm=true): una cuesta plata y
# la otra no, y así se distinguen a simple vista en los logs, en los permisos
# que se agreguen más adelante y en el cupo.
#
# Igual que /ask: pide login y descuenta del mismo cupo diario.
@app.post("/review/content")
async def review_content(
    request: ContentReviewRequest,
    user: Annotated[User, Depends(current_user)],
    quota: Annotated[DailyQuota, Depends(get_quota)],
    client: Annotated[AsyncAnthropic, Depends(get_client)],
) -> ClassReview:
    """Revisa una clase con las reglas y con Claude. Tiene costo: ver usage."""
    quota.take(user.id)
    try:
        # with_options() devuelve una COPIA del cliente con otra configuración,
        # sin tocar el original. Una clase grande, con Claude pensando, puede
        # tardar más que los 30 segundos que alcanzan para /ask.
        return await review_class_llm(
            client.with_options(timeout=90.0), request.events, request.class_name
        )
    except AssistantError as error:
        quota.give_back(user.id)
        raise HTTPException(status_code=503, detail=UNAVAILABLE) from error
