# tests/test_guides.py

import pytest

from latitud_assistant.guides import GuideFormatError, Step, load_guides, parse_guide

GUIDE = """\
# Cómo crear un curso
video: 8B7ncZ3Wa2w

[0:04] Abrir el panel de eventos.
[0:05] Tocar el botón "+"
       de la fila de cursos.
[1:13] Tocar "Crear".
"""


def test_parse_guide_lee_titulo_video_y_pasos():
    guide = parse_guide(GUIDE)
    assert guide.title == "Cómo crear un curso"
    assert guide.video_id == "8B7ncZ3Wa2w"
    assert guide.steps == (
        Step(4, "Abrir el panel de eventos."),
        Step(5, 'Tocar el botón "+" de la fila de cursos.'),  # dos líneas, un paso
        Step(73, 'Tocar "Crear".'),  # 1:13 = 73 segundos
    )


def test_url_apunta_al_segundo_del_paso():
    guide = parse_guide(GUIDE)
    assert guide.url(guide.steps[2]) == "https://youtu.be/8B7ncZ3Wa2w?t=73"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("video: 8B7ncZ3Wa2w\n[0:01] Paso.\n[0:02] Paso.", "línea 1"),
        ("# Título\nvideo: corto\n[0:01] Paso.", "línea 2"),
        ("# Título\nvideo: 8B7ncZ3Wa2w\nPaso sin tiempo.", "línea 3"),
        ("# Título\nvideo: 8B7ncZ3Wa2w\n[0:75] Segundos de más.", "línea 3"),
        ("# Título\nvideo: 8B7ncZ3Wa2w\n[0:09] Uno.\n\n[0:02] Dos.", "línea 5"),
        ("# Título\nvideo: 8B7ncZ3Wa2w", "falta"),  # sin pasos
    ],
)
def test_formato_invalido_dice_donde_esta_el_error(text, message):
    # match= verifica que el mensaje de la excepción contenga ese texto (es
    # una regex que se busca adentro del mensaje, no hace falta copiarlo entero).
    with pytest.raises(GuideFormatError, match=message):
        parse_guide(text, "prueba.md")


# Este test lee las guías REALES de video_guides/: si alguien rompe el formato
# de una al editarla, falla acá y no cuando un docente hace una pregunta.
def test_las_guias_del_proyecto_se_leen_bien():
    guides = load_guides()
    assert len(guides) == 5
    ids = [guide.video_id for guide in guides]
    assert len(set(ids)) == len(ids), "hay dos guías del mismo video"
