# ADR-001: Cómo se deploya el asistente

Fecha: 2026-12-16
Estado: propuesto

<!--
Borrador. El contexto y las opciones ya están completos, con lo que se construyó en
la semana 8. Decisión, pros, contras y lo que sigue lo escribís vos: es la parte
que fija lo aprendido (plan-estudio-system-design.md, módulo de deploy).
-->

## Contexto y problema

El asistente es una API en Python (FastAPI) que tiene que quedar publicada al lado de
la app. Latitud App ya corre en Railway (la API en Go y Postgres) y en Vercel (la web).

- Cuatro rutas: `/health` y `/review` no tienen costo. `/ask` (~USD 0.016 por pregunta)
  y `/review/content` (~USD 0.007 por clase) llaman a Claude y gastan saldo en cada uso.
- Hoy hay una sola instancia y pocos docentes. Ni la carga ni la latencia son un problema
  todavía. Lo que sí es un problema es el **gasto**: publicadas sin protección, cualquiera
  con la URL puede vaciar la cuenta de Anthropic.
- El login ya existe en la API de Go: es un JWT HS256 firmado con `JWT_SECRET`, que vence
  a los 7 días y lleva `user_id`, `role` y `org_id`.

Hay que decidir cuatro cosas: cómo se construye la imagen, qué pasa antes de cada deploy,
cómo cambia una versión por otra y cómo se protegen las rutas con costo.

## Opciones consideradas

**Imagen**
- Dockerfile multi-stage propio (implementado: `Dockerfile`, 307 MB, usuario sin root).
- Build automático de Railway (Railpack), sin Dockerfile.

**Antes de cada deploy**
- GitHub Actions corre `ruff`, `pytest` (Python 3.10 y 3.12) y `docker build`, y Railway
  espera a que pase ("Wait for CI") (implementado: `.github/workflows/ci.yml`).
- Que Railway deploye cada push directo, sin CI.

**Estrategia de deploy** (de la guía de ByteByteGo)
- Lo que hace Railway por defecto: levanta la versión nueva, espera a que `/health`
  responda 200 y recién ahí le pasa el tráfico y apaga la vieja.
- Blue-green, canary o rolling de verdad.

**Protección de `/ask` y `/review/content`**
- Verificar el JWT de Latitud en el asistente con la misma `JWT_SECRET`, aceptar solo
  `teacher` y `admin` y fijar un cupo diario por usuario, en memoria
  (implementado: `src/latitud_assistant/auth.py`, 20 por día por defecto).
- Preguntarle a la API de Go si el token es válido, en cada pedido.
- Una clave fija del asistente y un tope total por día.
- No publicar esas rutas: usarlas solo en local o por MCP.

## Decisión

<!-- Qué elegimos, en una o dos frases. -->

## Pros

<!-- Qué ganamos. -->

## Contras / costo

<!--
Qué perdemos o pagamos. Pistas para pensar:
- ¿Qué pasa si se filtra JWT_SECRET, ahora que vive en dos servicios?
- ¿Qué pasa con los contadores del cupo cuando el servicio se reinicia en un deploy?
- ¿Qué estrategia de ByteByteGo es la de Railway, y qué le falta para ser canary?
-->

## Cuándo usar vs. cuándo evitar

<!-- En qué situación esta decisión es la correcta, y en cuál sería un error. -->

## Qué nos haría cambiar de idea

<!--
La señal concreta. Por ejemplo: cuántas instancias harían falta para que el cupo en
memoria deje de servir, o qué gasto mensual obligaría a revisar el límite.
-->
