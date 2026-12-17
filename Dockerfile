# Dockerfile
#
# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ DOS ETAPAS (MULTI-STAGE)?
# ═══════════════════════════════════════════════════════════════════
# Etapa 1 (build): instala el proyecto y sus dependencias en un entorno
# virtual. Ahí pueden hacer falta herramientas que después sobran.
# Etapa 2 (runtime): parte de una imagen limpia y copia SOLO el entorno
# ya armado. La imagen final no lleva pip, ni caché de descargas, ni el
# código fuente suelto: es más chica y tiene menos cosas que atacar.
#
# Es lo mismo que en Java compilar con una imagen de Maven y correr el
# .jar en una imagen que solo tiene el JRE.
# ═══════════════════════════════════════════════════════════════════

# ── Etapa 1: build ──────────────────────────────────────────────────
FROM python:3.12-slim AS build

WORKDIR /src
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Primero solo pyproject.toml y el código: Docker guarda cada paso en
# caché y lo reutiliza mientras esos archivos no cambien.
COPY pyproject.toml README.md ./
COPY src ./src
# Sin -e: en producción el código se copia al entorno, no se enlaza.
RUN pip install --no-cache-dir .

# ── Etapa 2: runtime ────────────────────────────────────────────────
FROM python:3.12-slim

# PYTHONUNBUFFERED: los logs salen al instante (si no, Python los junta y
# Railway los muestra tarde). PYTHONDONTWRITEBYTECODE: sin archivos .pyc.
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY --from=build /opt/venv /opt/venv

# Corre con un usuario sin privilegios: si alguien encontrara una falla en
# la app, no sería root dentro del contenedor.
RUN useradd --create-home app
USER app

# Railway elige el puerto y lo pasa en la variable PORT. La forma "sh -c"
# es para que $PORT se reemplace; si no está (en tu máquina), usa 8000.
# --proxy-headers: Railway pone un proxy adelante, y así uvicorn ve la IP
# real de quien llama en vez de la del proxy.
EXPOSE 8000
CMD ["sh", "-c", "uvicorn latitud_assistant.api:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
