# src/latitud_assistant/knowledge.py
#
# Lo que el asistente sabe HOY sobre cómo se usa Latitud: un resumen corto
# escrito a mano, que viaja entero en cada pregunta.
#
# Es provisorio. En las semanas 3 a 5 lo reemplazan las guías de los videos
# de YouTube, y el RAG va a elegir qué parte mandar según la pregunta.
#
# Los nombres de los botones están copiados de la app. Si cambian en
# Latitud hay que cambiarlos acá: el asistente repite lo que dice este
# texto, aunque haya quedado viejo.

"""Información sobre el uso de Latitud que recibe el asistente."""

# Las triples comillas también sirven para un string de varias líneas
# (≈ los text blocks de Java 15+).
LATITUD_GUIDE = """\
Latitud es un atlas histórico interactivo para docentes. El contenido se
organiza en Cursos, que contienen Clases, que contienen Eventos ubicados en
un mapa.

CREAR UN CURSO: en el panel de eventos, tocar el botón "+" de la fila de
cursos, escribir el nombre y tocar "Crear".

CREAR UNA CLASE: elegir un curso, tocar el botón "+" de la fila de clases,
escribir el nombre y tocar "Crear".

CREAR UN EVENTO: tocar el botón "+" que está sobre el mapa. Buscar un lugar
por su nombre o tocar el mapa. Arrastrar el pin para ajustar la posición y
tocar "Usar esta ubicación". Se abre un formulario con nombre, fecha, era y
tipo; la clase, la fuente externa y la imagen son opcionales.

COMPARTIR UNA CLASE: elegir la clase y tocar el botón 🔗. Se genera un enlace
que se copia con "Copiar enlace". Quien lo recibe puede ver la clase sin
tener cuenta.

PRESENTAR EN EL AULA: tocar "▶ Presentar". Los eventos se recorren en orden
cronológico con las flechas a los costados de la tarjeta, o con las flechas
del teclado en la computadora. Se termina con "■ Salir".

SUMAR ALUMNOS: en el perfil del docente está el "Código de invitación". El
alumno lo escribe al registrarse.

PLANES: el plan gratuito permite 1 curso y hasta 3 clases por curso, con
eventos ilimitados. El Plan Docente no tiene límite de cursos ni de clases.
Los trabajos prácticos de alumnos requieren el Plan Institucional. Los planes
se ven en el perfil, en "Ver planes".
"""
