# src/latitud_assistant/__init__.py
#
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES UN PAQUETE Y POR QUÉ EXISTE ESTE ARCHIVO?
# ═══════════════════════════════════════════════════════════════════
# En Python, cada archivo .py es un MÓDULO, y una carpeta con módulos
# es un PAQUETE. Este __init__.py marca la carpeta `latitud_assistant`
# como paquete y se ejecuta la primera vez que alguien la importa.
#
# Equivalencias con Java:
#   archivo dates.py            ≈  una clase/archivo dentro de un package
#   carpeta latitud_assistant/  ≈  package com.latitud.assistant
#   from latitud_assistant.dates import parse_year
#                               ≈  import static com.latitud.assistant.Dates.parseYear;
#
# Diferencia clave: en Python NO hace falta que todo viva dentro de una
# clase. Una función puede existir suelta en un módulo (como parse_year),
# algo que en Java solo se logra con métodos `static`.
#
# Puede quedar vacío; acá solo tiene el docstring del paquete.
#
# ¿Por qué el código está en src/latitud_assistant y no en la raíz?
# Es el "src layout": obliga a INSTALAR el paquete (pip install -e .)
# para usarlo, así los tests prueban lo mismo que se va a desplegar y
# no un archivo suelto que casualmente estaba en la carpeta actual.
# ═══════════════════════════════════════════════════════════════════

"""Latitud Assistant: asistente de IA para Latitud App."""
