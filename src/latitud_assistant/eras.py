# src/latitud_assistant/eras.py
#
# Las eras históricas de Latitud y la función que dice a qué era pertenece
# un año. Espejo de ChronosMap/src/data/eras.config.js: si cambian los
# rangos allá, hay que cambiarlos acá.

"""Eras históricas de Latitud y búsqueda de era por año."""

# ─────────────────────────────────────────────────────────────────────────────
# IMPORTS
# ─────────────────────────────────────────────────────────────────────────────
# "from X import Y" trae solo Y y se usa sin prefijo: @dataclass
# (con "import dataclasses" habría que escribir @dataclasses.dataclass).
from dataclasses import dataclass


# ─────────────────────────────────────────────────────────────────────────────
# CLASE Era
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES UN DECORADOR Y QUÉ HACE @dataclass?
# ═══════════════════════════════════════════════════════════════════
# Un DECORADOR (la línea con @ arriba de una clase o función) es una
# función que recibe esa clase/función y la modifica o le agrega cosas.
# Se parece visualmente a una anotación de Java (@Override, @Entity),
# pero no es metadata pasiva: es código que se ejecuta.
#
# @dataclass lee los campos anotados (id: str, label: str, ...) y GENERA
# automáticamente:
#   __init__   → el constructor  Era("ancient", "Antigua", None, 500)
#   __repr__   → el toString()   Era(id='ancient', label='Antigua', ...)
#   __eq__     → el equals()     dos Era con los mismos campos son iguales
#
# Es el equivalente directo de un `record` de Java 16+.
#
# frozen=True la hace INMUTABLE: intentar `era.label = "x"` tira error
# (≈ campos final). Como además genera __hash__, se puede usar como
# clave de diccionario o dentro de un set.
#
# Los métodos con doble guion bajo (__init__, __eq__...) se llaman
# "dunder methods" (double underscore). Python los llama solo en
# momentos especiales: __init__ al construir, __eq__ al usar ==, etc.
# ═══════════════════════════════════════════════════════════════════
@dataclass(frozen=True)
class Era:
    # Campos de la clase: nombre + tipo. Sin `private`, sin getters:
    # se accede directo con era.id, era.label.
    id: str
    label: str
    start: int | None  # año inicial INCLUIDO; None = sin límite inferior
    end: int | None  # año final EXCLUIDO; None = sin límite superior

    # ═══════════════════════════════════════════════════════════════
    # ¿QUÉ ES `self`?
    # ═══════════════════════════════════════════════════════════════
    # Es el `this` de Java, pero EXPLÍCITO: todo método de instancia lo
    # recibe como primer parámetro. Al llamar era.contains(1492), Python
    # pasa `era` como self automáticamente; vos solo pasás el 1492.
    # Para acceder a un campo siempre hay que escribir self.start
    # (no alcanza con `start` solo, como pasa en Java con this opcional).
    # ═══════════════════════════════════════════════════════════════
    def contains(self, year: int) -> bool:
        # `is None` compara IDENTIDAD (¿es exactamente el objeto None?).
        # Para None siempre se usa `is`, nunca `==`: es la convención.
        #
        # `or` es de CORTOCIRCUITO, como || en Java: si self.start es
        # None, no evalúa `year >= self.start` (que fallaría comparando
        # un int con None).
        after_start = self.start is None or year >= self.start
        before_end = self.end is None or year < self.end
        return after_start and before_end


# ─────────────────────────────────────────────────────────────────────────────
# DATOS
# ─────────────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════
# ¿TUPLA O LISTA?
# ═══════════════════════════════════════════════════════════════════
#   lista  [a, b, c]  → mutable: se puede agregar, sacar, reordenar
#                       (≈ ArrayList)
#   tupla  (a, b, c)  → inmutable: queda fija al crearse
#                       (≈ List.of(...) de Java)
#
# Las eras no cambian en ejecución, así que van en tupla.
#
# La anotación tuple[Era, ...] significa "tupla de Eras, cualquier
# cantidad". Sin los "...", tuple[Era, str] sería "exactamente dos
# elementos: una Era y un str".
#
# Construimos cada Era pasando los argumentos POR POSICIÓN, en el orden
# de los campos: Era(id, label, start, end).
# ═══════════════════════════════════════════════════════════════════
ERAS: tuple[Era, ...] = (
    Era("ancient", "Antigua", None, 500),
    Era("medieval", "Medieval", 500, 1500),
    Era("modern", "Moderna", 1500, 1900),
    Era("contemporary", "Contemporánea", 1900, None),
)  # ← la coma final después del último elemento es válida y recomendada

# ═══════════════════════════════════════════════════════════════════
# ¿QUÉ ES UNA COMPREHENSION?
# ═══════════════════════════════════════════════════════════════════
# Es una forma compacta de construir una colección a partir de otra:
#
#   [expresión for x in colección]              → lista
#   {clave: valor for x in colección}           → diccionario (dict)
#   {expresión for x in colección}              → set
#   [expresión for x in colección if condición] → con filtro
#
# Esta línea arma el diccionario {"ancient": Era(...), "medieval": Era(...), ...}
# para buscar una era por id en O(1): ERAS_BY_ID["medieval"].
#
# En Java sería:
#   Arrays.stream(ERAS).collect(Collectors.toMap(Era::id, e -> e));
#
# dict[str, Era] = diccionario con claves str y valores Era (≈ Map<String, Era>).
# ═══════════════════════════════════════════════════════════════════
ERAS_BY_ID: dict[str, Era] = {era.id: era for era in ERAS}


# ─────────────────────────────────────────────────────────────────────────────
# FUNCIONES
# ─────────────────────────────────────────────────────────────────────────────
def era_for_year(year: int) -> Era:
    """Devuelve la era que contiene ese año. Las eras cubren toda la recta."""
    # ═══════════════════════════════════════════════════════════════
    # ¿QUÉ ES UN GENERADOR Y QUÉ HACE next()?
    # ═══════════════════════════════════════════════════════════════
    # `era for era in ERAS if era.contains(year)` es como una list
    # comprehension pero SIN corchetes: eso la vuelve un GENERADOR, que
    # produce los elementos de a uno y solo cuando se los piden (lazy,
    # como un Stream de Java). No arma ninguna lista en memoria.
    #
    # next() le pide el PRIMER elemento y deja de recorrer.
    # Equivale a:  Arrays.stream(ERAS).filter(e -> e.contains(year)).findFirst().get()
    #
    # Si ninguna era cumpliera, next() tiraría StopIteration. No puede
    # pasar porque las eras cubren todos los años (el test
    # test_eras_son_contiguas lo verifica).
    # ═══════════════════════════════════════════════════════════════
    return next(era for era in ERAS if era.contains(year))
