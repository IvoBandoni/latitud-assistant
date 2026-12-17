# src/latitud_assistant/auth.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ HACE FALTA ESTO?
# ═══════════════════════════════════════════════════════════════════
# /ask y /review/content gastan saldo de la API de Anthropic en cada uso.
# Publicadas sin protección, cualquiera que encuentre la URL puede
# vaciar la cuenta. Antes del deploy necesitan dos cosas:
#   1. LOGIN: solo entran docentes y admins de Latitud.
#   2. CUPO: cada usuario tiene un máximo de consultas por día.
#
# ═══════════════════════════════════════════════════════════════════
# ¿CÓMO SABEMOS QUIÉN ES, SI EL LOGIN LO HACE LA API DE GO?
# ═══════════════════════════════════════════════════════════════════
# Al hacer login, la API de Go (middleware/auth.go) entrega un JWT
# firmado con HS256 y la clave JWT_SECRET. Adentro viaja user_id, role,
# org_id y la expiración.
#
# Si este servicio conoce la MISMA JWT_SECRET, puede verificar la firma
# solo, sin preguntarle nada a la API de Go: si la firma coincide, el
# token lo emitió Latitud y nadie lo modificó. Es lo mismo que hace
# RequireAuth() en Go, pero escrito en Python.
#
# La contra: la clave ahora vive en dos servicios. Si se filtra de
# cualquiera de los dos, alguien puede fabricar tokens para la app
# entera. La alternativa (preguntarle a la API de Go "¿este token es
# válido?" en cada consulta) no comparte la clave, pero suma un viaje
# por la red y hace que el asistente se caiga si la API de Go se cae.
# Ver docs/adr-001-deploy.md.
# ═══════════════════════════════════════════════════════════════════

"""Login con el token de Latitud y cupo diario de consultas a Claude."""

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

logger = logging.getLogger(__name__)

# Los roles de models/user.go que pueden usar el asistente. Los alumnos y
# los usuarios de la red social no: el asistente es para quien arma clases.
ALLOWED_ROLES = frozenset({"teacher", "admin"})

# Consultas por usuario por día. Una revisión cuesta ~USD 0.007 y una
# pregunta ~USD 0.016: con 20, el peor caso es ~USD 0.32 por docente por día.
DEFAULT_DAILY_LIMIT = 20

# El día se cuenta en hora argentina (UTC-3, sin horario de verano): el cupo
# se renueva a la medianoche del docente, no a las 21 h.
ARGENTINA = timezone(timedelta(hours=-3))


# ─────────────────────────────────────────────────────────────────────────────
# EL USUARIO
# ─────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class User:
    """Lo que necesitamos del token: quién es y qué rol tiene."""

    id: int
    role: str


# HTTPBearer lee el header "Authorization: Bearer <token>" (≈ el
# strings.TrimPrefix de RequireAuth). Con auto_error=False no responde él
# mismo cuando falta: lo decidimos nosotros, con nuestro mensaje en español.
_bearer = HTTPBearer(auto_error=False)

UNAUTHORIZED = "Iniciá sesión en Latitud para usar el asistente."


def _secret() -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        # Sin clave no se puede verificar a nadie: cerramos en vez de dejar
        # pasar a todos. El 503 dice "problema nuestro", no "problema tuyo".
        logger.error("Falta JWT_SECRET: el asistente no puede verificar el login")
        raise HTTPException(status_code=503, detail="El asistente no está disponible.")
    return secret


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    """Verifica el token de Latitud y devuelve el usuario.

    Responde 401 si no hay token o no es válido, y 403 si el rol no puede
    usar el asistente.
    """
    if credentials is None:
        raise HTTPException(status_code=401, detail=UNAUTHORIZED)

    try:
        # algorithms=["HS256"] es una lista CERRADA: un token que diga
        # "alg": "none" (sin firma) se rechaza. Es el mismo cuidado que el
        # chequeo de SigningMethodHMAC en Go.
        # require=["exp"]: un token sin vencimiento no lo emitió Latitud.
        claims = jwt.decode(
            credentials.credentials,
            _secret(),
            algorithms=["HS256"],
            options={"require": ["exp"]},
        )
        user = User(id=int(claims["user_id"]), role=str(claims["role"]))
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as error:
        # Vencido, mal firmado o sin los datos esperados: para quien llama
        # es lo mismo. El motivo queda en el log.
        logger.info("Token rechazado: %s", error)
        raise HTTPException(status_code=401, detail=UNAUTHORIZED) from error

    if user.role not in ALLOWED_ROLES:
        raise HTTPException(
            status_code=403, detail="El asistente es para docentes y administradores."
        )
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
