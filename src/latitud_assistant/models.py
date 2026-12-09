# src/latitud_assistant/models.py
#
# Los datos que vienen de la API de Latitud (Go), representados como
# clases de Python.

"""Modelos de datos que vienen de la API de Latitud."""

from dataclasses import dataclass


# ─────────────────────────────────────────────────────────────────────────────
# Event
# ─────────────────────────────────────────────────────────────────────────────
# Refleja una parte de `EventResponse` de la API Go: solo los campos que
# usa el revisor por ahora. Cuando conectemos la API real (semana 2+),
# este modelo va a pasar a ser un modelo de Pydantic, que además de
# declarar los tipos los VALIDA al recibir el JSON.
@dataclass(frozen=True)
class Event:
    """Evento de una clase de Latitud."""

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
    # ⚠ Trampa clásica: nunca usar una lista como valor por defecto
    # (tags: list = []). Esa lista se crearía UNA sola vez y la
    # compartirían todos los objetos. Para eso existe
    # field(default_factory=list). Con str y None no hay problema
    # porque son inmutables.
    # ═══════════════════════════════════════════════════════════════
    description: str = ""  # Markdown
    source_url: str | None = None
    image_url: str | None = None
