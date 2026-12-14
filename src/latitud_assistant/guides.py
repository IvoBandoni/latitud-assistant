# src/latitud_assistant/guides.py
#
# Las guías de los videos de YouTube de Latitud. Los videos no tienen audio,
# así que no hay subtítulos de dónde sacar el texto: cada guía se escribió
# mirando el video, y está en video_guides/ como un archivo Markdown:
#
#   # Cómo crear tu primer curso en Latitud App     ← título del video
#   video: 8B7ncZ3Wa2w                             ← id del video en YouTube
#
#   [0:05] Tocar el botón "+" de la fila de cursos.  ← un paso y su segundo
#   [0:06] Se abre la ventana "Nuevo curso". Escribir
#          el nombre del curso.                      ← sigue el paso anterior
#
# Cada paso sabe en qué segundo del video aparece. Así el asistente va a
# poder citar el momento exacto: https://youtu.be/8B7ncZ3Wa2w?t=5
#
# Si la app cambia (un botón nuevo, otro nombre), hay que corregir la guía
# aunque el video no cambie: el asistente repite lo que dice este texto.

"""Guías de los videos de Latitud, con el segundo en que aparece cada paso."""

import re
from dataclasses import dataclass
from importlib.resources import files

# ─────────────────────────────────────────────────────────────────────────────
# TIPOS
# ─────────────────────────────────────────────────────────────────────────────
YOUTUBE_URL = "https://youtu.be/{video_id}?t={seconds}"


@dataclass(frozen=True)
class Step:
    """Un paso de la guía y el segundo del video en que aparece."""

    seconds: int
    text: str


@dataclass(frozen=True)
class Guide:
    """La guía de un video."""

    video_id: str
    title: str
    steps: tuple[Step, ...]

    def url(self, step: Step) -> str:
        """Enlace al video, justo en el momento de ese paso."""
        # str.format() reemplaza cada {nombre} por el argumento con ese nombre
        # (≈ String.format, pero con nombres en vez de %s).
        return YOUTUBE_URL.format(video_id=self.video_id, seconds=step.seconds)


class GuideFormatError(ValueError):
    """Una guía no respeta el formato. El mensaje dice el archivo y la línea."""


# ─────────────────────────────────────────────────────────────────────────────
# LEER UNA GUÍA
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ SON ESTAS EXPRESIONES REGULARES?
# ═══════════════════════════════════════════════════════════════════
# re.compile() prepara el patrón una sola vez (≈ Pattern.compile de Java).
# La r delante del string es un "raw string": la \ no escapa nada, así
# \d llega tal cual al motor de regex en vez de tener que escribir \\d.
#
#   (?P<nombre>...)  → un GRUPO CON NOMBRE: después se lee con
#                      match["nombre"] (en Java sería (?<nombre>...))
#   \d+              → uno o más dígitos
#   [0-5]\d          → los segundos: de 00 a 59
#   \s+              → uno o más espacios
#   (.+)             → el resto de la línea
#
# Los ids de YouTube tienen siempre 11 caracteres: letras, dígitos, - y _.
# ═══════════════════════════════════════════════════════════════════
_TITLE = re.compile(r"#\s+(?P<title>.+)")
_VIDEO = re.compile(r"video:\s*(?P<id>[A-Za-z0-9_-]{11})")
_STEP = re.compile(r"\[(?P<min>\d+):(?P<sec>[0-5]\d)\]\s+(?P<text>.+)")


def parse_guide(text: str, source: str = "<texto>") -> Guide:
    """Lee una guía. Tira GuideFormatError si algo no respeta el formato.

    `source` es el nombre del archivo, solo para los mensajes de error.
    """
    # Nos quedamos con las líneas que tienen algo, junto con su número
    # (empezando en 1, como las muestra el editor). enumerate() devuelve
    # pares (índice, elemento), como un for con contador.
    lines = [(n, line.strip()) for n, line in enumerate(text.splitlines(), 1)]
    lines = [(n, line) for n, line in lines if line]

    # Una función definida ADENTRO de otra ve sus variables (acá, `source`).
    # Sirve para no repetir el armado del mensaje.
    def error(n: int, message: str) -> GuideFormatError:
        return GuideFormatError(f"{source}, línea {n}: {message}")

    if len(lines) < 3:
        raise GuideFormatError(f"{source}: falta el título, el video o los pasos")

    # El operador := ("walrus") asigna Y devuelve el valor: así se guarda el
    # resultado de fullmatch y se pregunta por él en la misma línea.
    (n, line), *rest = lines  # desarma la lista: el primero y el resto
    if not (title := _TITLE.fullmatch(line)):
        raise error(n, 'la primera línea tiene que ser el título: "# ..."')

    (n, line), *rest = rest
    if not (video := _VIDEO.fullmatch(line)):
        raise error(n, 'la segunda línea tiene que ser "video: <id de 11 caracteres>"')

    # Los pasos. Una línea sin [m:ss] continúa el texto del paso anterior,
    # así un paso largo se puede partir en varias líneas.
    steps: list[Step] = []
    for n, line in rest:
        if match := _STEP.fullmatch(line):
            seconds = int(match["min"]) * 60 + int(match["sec"])
            # steps[-1] es el ÚLTIMO elemento (los índices negativos cuentan
            # desde el final).
            if steps and seconds < steps[-1].seconds:
                raise error(n, "los tiempos tienen que ir en orden")
            steps.append(Step(seconds, match["text"]))
        elif steps:
            last = steps.pop()
            steps.append(Step(last.seconds, f"{last.text} {line}"))
        else:
            raise error(
                n, 'el primer paso tiene que empezar con su tiempo: "[m:ss] ..."'
            )

    return Guide(video["id"], title["title"], tuple(steps))


# ─────────────────────────────────────────────────────────────────────────────
# LEER TODAS
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿POR QUÉ importlib.resources Y NO UNA RUTA?
# ═══════════════════════════════════════════════════════════════════
# Las guías viajan DENTRO del paquete (≈ src/main/resources en Maven).
# files("latitud_assistant") encuentra la carpeta del paquete esté donde
# esté instalado, sin depender de desde dónde se ejecute el programa
# (≈ getClass().getResource(...) en Java).
# ═══════════════════════════════════════════════════════════════════
def load_guides() -> list[Guide]:
    """Lee todas las guías de video_guides/, ordenadas por nombre de archivo."""
    folder = files("latitud_assistant") / "video_guides"
    paths = sorted(
        (path for path in folder.iterdir() if path.name.endswith(".md")),
        key=lambda path: path.name,  # lambda = función anónima (≈ p -> p.name)
    )
    return [parse_guide(path.read_text(encoding="utf-8"), path.name) for path in paths]
