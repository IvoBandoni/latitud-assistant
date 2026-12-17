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
  a los 7 días y lleva `user_id`, `role` y `org_id`. El **plan no viaja en el token**: es
  de la organización (`free`, `docente`, `institucional`) y puede cambiar en cualquier
  momento. `GET /api/auth/me` lo devuelve como `org_plan`.
- Decisión de negocio (2026-12-16): el asistente es solo para el plan Institucional,
  cuyo precio cubre el costo de Claude. Se mide el uso con la escuela piloto hasta
  febrero antes de abrirlo a otros planes.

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
- Reenviar el token a `GET /api/auth/me` de la API de Go, que lo valida y devuelve rol
  y plan; guardar la respuesta 5 minutos; aceptar solo `teacher`/`admin` de plan
  Institucional, con un cupo diario por usuario en memoria
  (implementado: `src/latitud_assistant/auth.py`, 20 por día por defecto).
- Verificar la firma del JWT en el asistente, con una copia de `JWT_SECRET`
  (se implementó primero y se reemplazó: igual había que consultar el plan).
- Una clave fija del asistente y un tope total por día.
- No publicar esas rutas: usarlas solo en local o por MCP.

## Decisión

<!-- Qué elegimos, en una o dos frases. -->

## Pros

<!-- Qué ganamos. -->

## Contras / costo

<!--
Qué perdemos o pagamos. Pistas para pensar:
- ¿Qué pasa con el asistente si la API de Go se cae? ¿Y si una escuela deja el plan,
  cuánto tarda en perder el acceso?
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
