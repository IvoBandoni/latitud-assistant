# src/latitud_assistant/knowledge.py
#
# Lo que el asistente sabe HOY sobre cómo se usa Latitud: un resumen corto
# escrito a mano, que viaja entero en cada pregunta.
#
# Va junto con las guías de los videos (video_guides/). Cubre lo que los
# videos no muestran: acceso, cuenta, planes, compartir, presentar.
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

ACCESO: Latitud se usa desde el navegador, entrando a app.latitudapp.com. No
hace falta instalar nada, y se puede abrir desde la computadora o desde el
navegador del celular. Necesita conexión a internet: sin internet no funciona.
Por ahora no hay una aplicación para descargar en las tiendas.

SOPORTE: por mail a ivobandoni0@gmail.com (aparece al pie del perfil) o por
WhatsApp al 2324501357.

CONTRASEÑA OLVIDADA: por ahora no existe la opción de recuperar la
contraseña. Hay que escribir a soporte por mail o WhatsApp. Hasta que exista
esa opción, soporte da de baja la cuenta para que el docente pueda
registrarse de nuevo. Atención: al dar de baja la cuenta se pierde todo lo
que tenía (cursos, clases y eventos).

PANEL DE EVENTOS: se abre tocando la barra de abajo del mapa, la que dice
cuántos eventos hay. Tiene la fila de cursos, la fila de clases y la lista de
eventos.

CREAR UN CURSO: en el panel de eventos, tocar el botón "+" de la fila de
cursos, escribir el nombre y tocar "Crear".

CREAR UNA CLASE: elegir un curso, tocar el botón "+" de la fila de clases,
escribir el nombre y tocar "Crear".

BOTONES DE LAS FILAS DE CURSOS Y CLASES:
- 📋 (fila de cursos): muestra un resumen de todas las clases, agrupadas por
  curso.
- ⚙ (en las dos filas): permite cambiarle el nombre a un curso o a una clase,
  o eliminarlo.
- 🔗 (fila de clases): genera el enlace para compartir la clase.
- TPs (fila de clases): trabajos prácticos en los que cada alumno arma su
  propio mapa. Es una función que llega próximamente.

CREAR UN EVENTO: primero tocar el botón naranja "+" que está abajo a la
derecha del mapa. Después hay dos formas de ubicar el evento:
- Tocar el lugar en el mapa: el formulario se abre en ese momento.
- Buscar el lugar por su nombre en el buscador que aparece arriba, elegir un
  resultado, arrastrar el pin para ajustar la posición y tocar "Usar esta
  ubicación".
"Cancelar" sale sin crear nada. El formulario pide nombre, fecha, era y tipo.
Son opcionales el curso y la clase, la descripción, la fuente externa (un
enlace, por ejemplo a Wikipedia o YouTube) y la imagen. Cada evento tiene
una sola imagen: no se pueden agregar varias. Se termina con "Crear evento".

EDITAR O ELIMINAR UN EVENTO: tocar el evento en el mapa o en la lista del
panel para abrir su ficha. Arriba a la derecha de la ficha, el lápiz ✎ abre
"Editar evento" (los cambios se guardan con "Guardar cambios") y el tacho 🗑
elimina el evento, después de pedir confirmación.

COMPARTIR UNA CLASE: elegir la clase y tocar el botón 🔗. Aparece una
ventanita con el enlace y dos botones: "Copiar enlace" y "Cerrar". Quien
recibe el enlace puede ver la clase sin tener cuenta.

PRESENTAR EN EL AULA: tocar "▶ Presentar". Los eventos se recorren en orden
cronológico con las flechas a los costados de la tarjeta, o con las flechas
del teclado en la computadora. Se termina con "■ Salir".

SUMAR ALUMNOS: en el perfil del docente está el "Código de invitación". El
alumno lo escribe al registrarse.

PLANES: el plan gratuito permite 1 curso y hasta 3 clases por curso, con
eventos ilimitados. El Plan Docente no tiene límite de cursos ni de clases.
Los planes se ven en el perfil, en "Ver planes". Para suscribirse al Plan
Docente se toca "Contratar", y el pago se hace en Mercado Pago. El Plan
Institucional se pide con el botón "Contactar".

CANCELAR LA SUSCRIPCIÓN: quien tiene el Plan Docente ve en su perfil el
enlace "Cancelar suscripción →". Abre la página de suscripciones de Mercado
Pago, y ahí se cancela. Para dudas sobre un cobro, escribir a soporte.
"""
