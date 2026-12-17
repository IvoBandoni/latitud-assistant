# src/latitud_assistant/latitud.py
#
# Dónde está la API Go de Latitud. La usan dos módulos: auth.py (para saber
# quién es el usuario y qué plan tiene) y mcp_server.py (para leer clases
# compartidas). Por eso vive acá y no repetida en cada uno.

"""Dirección de la API Go de Latitud."""

import os

# La API en producción. La variable de entorno LATITUD_API_URL la cambia,
# por ejemplo para apuntar a una copia local (http://localhost:8080).
DEFAULT_LATITUD_API_URL = "https://chronosmap-production-66c6.up.railway.app"


def latitud_api_url() -> str:
    return os.environ.get("LATITUD_API_URL", DEFAULT_LATITUD_API_URL)
