# src/latitud_assistant/models.py
#
# Los datos que vienen de la API de Latitud (Go), representados como
# clases de Python.

"""Modelos de datos que vienen de la API de Latitud."""

from pydantic import BaseModel, ConfigDict


# ─────────────────────────────────────────────────────────────────────────────
# Event
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES PYDANTIC Y POR QUÉ YA NO ES UN @dataclass?
# ═══════════════════════════════════════════════════════════════════
# En dates.py vimos que Python NO verifica los type hints al ejecutar.
# Con un dataclass, Event(id="hola", ...) se crea sin quejarse. Está bien
# para datos que armamos nosotros, pero un JSON que llega de afuera puede
# traer cualquier cosa.
#
# Pydantic usa esos mismos type hints para VALIDAR: si falta un campo o
# el tipo no corresponde, tira un ValidationError que dice cuál fue.
# Alcanza con heredar de BaseModel.
#
# En Java sería juntar Jackson (JSON → objeto) con Bean Validation
# (@NotNull, @Valid).
#
# Regla práctica: Pydantic en el BORDE (datos que entran), dataclass para
# lo interno (Era, Issue).
# ═══════════════════════════════════════════════════════════════════
#
# Refleja una parte de `EventResponse` de la API Go. El JSON real trae más
# campos (type, coordinates, org_id...): Pydantic ignora los que no están
# declarados acá, así que se puede mandar el evento completo.
class Event(BaseModel):
    """Evento de una clase de Latitud."""

    # El equivalente a frozen=True de los dataclasses: inmutable.
    model_config = ConfigDict(frozen=True)

    # Campos OBLIGATORIOS: sin valor por defecto, hay que pasarlos sí o sí.
    id: int
    name: str
    date: str  # texto libre, como en la base: "1492", "480 a.C."
    era: str  # "ancient" | "medieval" | "modern" | "contemporary"

    # ═══════════════════════════════════════════════════════════════
    # VALORES POR DEFECTO Y ARGUMENTOS CON NOMBRE
    # ═══════════════════════════════════════════════════════════════
    # Los campos con `= valor` son OPCIONALES al construir. Python exige
    # que vayan DESPUÉS de los obligatorios (igual que en una función:
    # def f(a, b=1) es válido, def f(a=1, b) no).
    #
    # Esto reemplaza la sobrecarga de constructores de Java: en vez de
    # escribir 3 constructores, un solo constructor con opcionales.
    #
    # Además, en Python se puede pasar cualquier argumento POR NOMBRE:
    #   Event(id=1, name="Mayo", date="1810", era="modern", source_url="...")
    # Así no importa el orden y se lee mucho mejor. Los tests lo usan.
    #
    # ⚠ Trampa clásica: en una FUNCIÓN, nunca usar una lista como valor
    # por defecto (def f(tags=[])). Esa lista se crea UNA sola vez y la
    # comparten todas las llamadas. Pydantic se cuida solo de esto (copia
    # el valor), pero las funciones comunes no. Con str y None no hay
    # problema, porque son inmutables.
    # ═══════════════════════════════════════════════════════════════
    description: str = ""  # Markdown
    source_url: str | None = None
    image_url: str | None = None
