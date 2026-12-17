# src/latitud_assistant/auth.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ HACE FALTA ESTO?
# ═══════════════════════════════════════════════════════════════════
# /ask y /review/content gastan saldo de la API de Anthropic en cada uso.
# Publicadas sin protección, cualquiera que encuentre la URL puede
# vaciar la cuenta. Antes del deploy necesitan tres cosas:
#   1. LOGIN: la persona inició sesión en Latitud.
#   2. PLAN: es docente o admin de una institución con plan Institucional
#      (el precio de ese plan cubre lo que cuesta Claude).
#   3. CUPO: cada usuario tiene un máximo de consultas por día.
#
# ═══════════════════════════════════════════════════════════════════
# ¿CÓMO SABEMOS QUIÉN ES, SI EL LOGIN LO HACE LA API DE GO?
# ═══════════════════════════════════════════════════════════════════
# Le preguntamos a ella. El frontend ya manda el token de Latitud
# ("Authorization: Bearer ..."); nosotros lo reenviamos a
# GET /api/auth/me, que lo verifica y devuelve el usuario con su rol y el
# plan de su organización (org_plan).
#
# ¿Por qué no verificar la firma del token acá mismo? Se podría, copiando
# la JWT_SECRET de la API de Go. Pero el plan NO viaja en el token (es de
# la organización y puede cambiar en cualquier momento), así que igual
# habría que consultar la API. Y con la consulta, copiar la clave no
# suma nada y agrega un riesgo: si se filtra de cualquiera de los dos
# servicios, alguien puede fabricar logins para toda la app.
#
# Para no consultar en CADA pedido, guardamos la respuesta 5 minutos.
# El costo: si una institución deja el plan, sus docentes pueden seguir
# usando el asistente hasta 5 minutos más. Ver docs/adr-001-deploy.md.
# ═══════════════════════════════════════════════════════════════════

"""Login con el token de Latitud, plan Institucional y cupo diario."""

import hashlib
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Annotated

import httpx2
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from latitud_assistant.latitud import latitud_api_url

logger = logging.getLogger(__name__)

# Los roles de models/user.go que pueden usar el asistente. Los alumnos no:
# el asistente es para quien arma clases.
ALLOWED_ROLES = frozenset({"teacher", "admin"})

# Los planes de models/organization.go que lo incluyen.
ALLOWED_PLANS = frozenset({"institucional"})

# Cuánto tiempo confiamos en lo que respondió /api/auth/me.
CACHE_SECONDS = 300

# Consultas por usuario por día. Una revisión cuesta ~USD 0.007 y una
# pregunta ~USD 0.016: con 20, el peor caso es ~USD 0.32 por docente por día.
DEFAULT_DAILY_LIMIT = 20

# El día se cuenta en hora argentina (UTC-3, sin horario de verano): el cupo
# se renueva a la medianoche del docente, no a las 21 h.
ARGENTINA = timezone(timedelta(hours=-3))

UNAUTHORIZED = "Iniciá sesión en Latitud para usar el asistente."
NOT_A_TEACHER = "El asistente es para docentes y administradores."
NOT_INCLUDED = "El asistente está incluido en el plan Institucional."
UNAVAILABLE = "El asistente no está disponible en este momento."


# ─────────────────────────────────────────────────────────────────────────────
# EL USUARIO
# ─────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class User:
    """Lo que necesitamos saber de quien llama."""

    id: int
    role: str
    plan: str


# HTTPBearer lee el header "Authorization: Bearer <token>". Con
# auto_error=False no responde él mismo cuando falta: lo decidimos nosotros,
# con nuestro mensaje en español.
_bearer = HTTPBearer(auto_error=False)


# Un solo cliente HTTP para toda la aplicación (reutiliza las conexiones).
@lru_cache
def get_latitud() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(base_url=latitud_api_url(), timeout=10.0)


class UserCache:
    """Recuerda por unos minutos quién es el dueño de cada token."""

    # `now` se reemplaza en los tests para simular que pasó el tiempo.
    def __init__(
        self, seconds: float = CACHE_SECONDS, now: Callable[[], float] = time.monotonic
    ) -> None:
        self.seconds = seconds
        self._now = now
        self._users: dict[str, tuple[float, User]] = {}

    # Guardamos un hash del token y no el token: si alguien llegara a ver la
    # memoria del proceso, no encontraría logins listos para usar.
    @staticmethod
    def _key(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def get(self, token: str) -> User | None:
        entry = self._users.get(self._key(token))
        if entry is None or entry[0] < self._now():
            return None
        return entry[1]

    def put(self, token: str, user: User) -> None:
        # Cada tanto tiramos los vencidos, para que el diccionario no crezca
        # para siempre con tokens que nadie vuelve a usar.
        if len(self._users) > 1000:
            now = self._now()
            self._users = {k: v for k, v in self._users.items() if v[0] >= now}
        self._users[self._key(token)] = (self._now() + self.seconds, user)


@lru_cache
def get_user_cache() -> UserCache:
    return UserCache()


async def _fetch_user(latitud: httpx2.AsyncClient, token: str) -> User:
    """Le pregunta a la API de Go de quién es el token."""
    try:
        response = await latitud.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {token}"}
        )
    except httpx2.HTTPError as error:
        logger.error("No pude consultar /api/auth/me: %s", error)
        raise HTTPException(status_code=503, detail=UNAVAILABLE) from error

    # 401: token inválido o vencido. 404: el usuario ya no existe.
    if response.status_code in (401, 404):
        raise HTTPException(status_code=401, detail=UNAUTHORIZED)
    if response.status_code != 200:
        logger.error("/api/auth/me respondió %d", response.status_code)
        raise HTTPException(status_code=503, detail=UNAVAILABLE)

    try:
        data = response.json()["user"]
        return User(
            id=int(data["id"]), role=str(data["role"]), plan=str(data["org_plan"])
        )
    except (ValueError, KeyError, TypeError) as error:
        # La API de Go cambió la forma de la respuesta: problema nuestro.
        logger.error("/api/auth/me devolvió algo inesperado: %s", error)
        raise HTTPException(status_code=503, detail=UNAVAILABLE) from error


async def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    latitud: Annotated[httpx2.AsyncClient, Depends(get_latitud)],
    cache: Annotated[UserCache, Depends(get_user_cache)],
) -> User:
    """Devuelve el usuario si puede usar el asistente.

    401 sin login válido; 403 si no es docente o admin, o si su institución
    no tiene el plan Institucional.
    """
    if credentials is None:
        raise HTTPException(status_code=401, detail=UNAUTHORIZED)
    token = credentials.credentials

    user = cache.get(token)
    if user is None:
        user = await _fetch_user(latitud, token)
        # Se guarda aunque no tenga permiso: así un usuario sin plan que
        # insiste no genera una consulta a la API de Go en cada intento.
        cache.put(token, user)

    if user.role not in ALLOWED_ROLES:
        raise HTTPException(status_code=403, detail=NOT_A_TEACHER)
    if user.plan not in ALLOWED_PLANS:
        raise HTTPException(status_code=403, detail=NOT_INCLUDED)
    return user


# ─────────────────────────────────────────────────────────────────────────────
# EL CUPO
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ EN MEMORIA Y NO EN UNA BASE DE DATOS?
# ═══════════════════════════════════════════════════════════════════
# Un diccionario {usuario: (día, cuántas)} alcanza mientras corra UNA
# sola instancia del servicio, que es lo que hay en Railway. Dos
# limitaciones, aceptadas a propósito:
#   - Si el servicio se reinicia (un deploy, por ejemplo), los contadores
#     vuelven a cero. En el peor caso un docente gasta un cupo extra ese
#     día: unos centavos.
#   - Con dos instancias, cada una tendría su propio contador. Si algún
#     día hacen falta, el contador se muda a Redis o a Postgres.
# ═══════════════════════════════════════════════════════════════════
class DailyQuota:
    """Cuenta las consultas de cada usuario y corta al llegar al límite."""

    # `today` se puede reemplazar en los tests para simular que pasó el día
    # sin esperar a la medianoche (≈ inyectar un Clock en Java).
    def __init__(
        self,
        limit: int,
        today: Callable[[], date] = lambda: datetime.now(ARGENTINA).date(),
    ) -> None:
        self.limit = limit
        self._today = today
        self._used: dict[int, tuple[date, int]] = {}

    def used(self, user_id: int) -> int:
        day, count = self._used.get(user_id, (None, 0))
        # Un contador de otro día ya no cuenta.
        return count if day == self._today() else 0

    def take(self, user_id: int) -> None:
        """Descuenta una consulta. Responde 429 si ya no quedan."""
        # No hay await entre leer y escribir el contador: FastAPI corre las
        # rutas async en un solo hilo, así que dos pedidos del mismo usuario
        # no pueden pisarse acá (en Java haría falta un synchronized).
        count = self.used(user_id)
        if count >= self.limit:
            raise HTTPException(
                status_code=429,
                detail=f"Llegaste al límite de {self.limit} consultas por hoy. "
                "Mañana se renueva.",
            )
        self._used[user_id] = (self._today(), count + 1)

    def give_back(self, user_id: int) -> None:
        """Devuelve una consulta que no se pudo responder.

        Si Claude falla, el docente no recibió nada: no tiene sentido que
        pierda una consulta por un problema nuestro.
        """
        count = self.used(user_id)
        if count > 0:
            self._used[user_id] = (self._today(), count - 1)


def _daily_limit() -> int:
    value = os.environ.get("ASSISTANT_DAILY_LIMIT")
    try:
        return int(value) if value else DEFAULT_DAILY_LIMIT
    except ValueError:
        logger.warning(
            "ASSISTANT_DAILY_LIMIT=%r no es un número: uso %d",
            value,
            DEFAULT_DAILY_LIMIT,
        )
        return DEFAULT_DAILY_LIMIT


# Uno solo para toda la aplicación, como el cliente de Claude en api.py.
@lru_cache
def get_quota() -> DailyQuota:
    return DailyQuota(_daily_limit())
