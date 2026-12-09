"""Modelos de datos que vienen de la API de Latitud."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    """Evento de una clase, con los campos que usa el revisor.

    Refleja parte de `EventResponse` de la API Go. Los campos con valor por
    defecto van al final, igual que los parámetros opcionales en Python.
    """

    id: int
    name: str
    date: str
    era: str
    description: str = ""
    source_url: str | None = None
    image_url: str | None = None
