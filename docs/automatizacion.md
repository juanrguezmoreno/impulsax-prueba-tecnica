# Propuesta de automatización diaria y escalado

Respuesta al punto del enunciado: cómo automatizarlo a diario y cómo escalarlo
a las plataformas autonómicas / enfoque SaaS.

## 1. Automatización diaria

El pipeline construido en esta prueba (`src/pipeline.py` → `src/clasificar.py`)
ya es la pieza reutilizable: solo cambia *cuándo* se ejecuta y *con qué datos*.

**Por qué no hace falta rehacer nada de cero**: el ZIP mensual se regenera a
diario a las 05:00, y cada snapshot ya trae el historial completo de
`ValidNoticeInfo`/`DOC_CN` que necesita la regla `min(IssueDate)`. Para
producción diaria no conviene esperar al ZIP mensual (puede pesar cientos de
MB y solo interesa lo nuevo): se cambia la fuente de `fetch_sources.py` al
**feed ATOM diario** (`.../sindicacion_<id>/<nombre>.atom`, ya usado y
documentado en la Fase 1), que trae solo las últimas horas de actividad.

**Arquitectura mínima** (sin sobre-ingeniería, coherente con lo ya construido):

```
Cron diario (p. ej. 06:00, una vez pasada la regeneración de las 05:00)
  → fetch_sources.py --atom   (descarga el feed del día, append a un
                                almacén histórico local en vez de sobrescribir,
                                porque el min(DOC_CN) necesita ver el mes
                                completo para detectar republicaciones)
  → pipeline.py                (misma lógica, sobre el acumulado)
  → clasificar.py               (misma lógica; la "revisión manual" del
                                 día pasa a ser SOLO de los candidatos NUEVOS
                                 de ámbito, no de todo el histórico)
  → fetch_documents.py          (solo de los nuevos candidatos)
  → aviso (email/Slack) con los nuevos candidatos del día + enlace al Excel
```

**Lo único que no se automatiza del todo, por diseño**: la revisión
individual de ámbito (paso 8, "un CPV no incluye automáticamente"). Con
tráfico diario real el volumen de candidatos nuevos por día es pequeño
(en este corte, 40 candidatos en todo un mes → sostenible revisar a mano cada
día los pocos nuevos). Se puede asistir con un clasificador (ver §3), pero
la decisión final de un humano sobre los casos dudosos es, con la evidencia
de esta prueba (p. ej. "inteligencia comercial" ≠ IA), lo que separa un
resultado correcto de uno ruidoso.

**Coste de mantener el histórico**: construido para correr sobre la máquina
local en esta prueba; en producción, la base de `ContractFolderID`+`órgano` y
sus fechas `DOC_CN` cabe en una tabla SQLite/Postgres pequeña (unas decenas
de miles de filas al año), no requiere infraestructura pesada.

## 2. Escalado a las plataformas autonómicas

**Lo que ya cubre esta prueba**: la fuente 1044 agrega varias plataformas
autonómicas, pero con un CODICE reducido (sin importe con IVA, criterios de
adjudicación, prórrogas ni lugar de presentación — documentado en
`CLAUDE.md`). El hallazgo del campo de importe intercambiado en la
plataforma de Galicia (`research/validation.md` §4) demuestra que **no todas
las plataformas exportan con la misma fiabilidad**, así que escalar no es
solo "sumar más fuentes": hace falta validar cada una.

**Estrategia de escalado por fases, no todo de golpe**:

1. **Fase A — ya hecha**: sindicación nacional agregada (1044) + PLACSP (643).
   Cubre la mayoría de comunidades, con las limitaciones de campo ya
   documentadas.
2. **Fase B — plataformas con sindicación propia no agregada en 1044**:
   algunas comunidades (p. ej. Euskadi, como se vio en esta prueba, sí
   aparece agregada; otras pueden no estarlo) publican su propio feed Atom/
   CODICE independiente. Añadir cada una es mecánicamente idéntico a lo ya
   construido (`src/pipeline.py` ya trata "fuente" como un parámetro), pero
   cada plataforma nueva necesita el mismo trabajo de verificación hecho
   aquí para 643/1044: comprobar namespaces, cobertura de campos, y
   contrastar al menos un expediente contra su ficha oficial antes de
   confiar en sus importes (como se hizo con Galicia).
3. **Fase C — plataformas sin sindicación estructurada**: si alguna
   comunidad solo publica vía buscador web sin feed descargable, la opción
   es scraping dirigido con Playwright (ya usado en esta prueba para
   verificación y búsqueda complementaria), pero es la opción más frágil y
   cara de mantener — se reserva para el final, solo si de verdad faltan
   licitaciones relevantes sin otra vía.

**Regla operativa**: nunca incorporar una fuente nueva sin repetir el mismo
proceso de verificación de esta prueba (firma del fichero, estructura real,
cobertura de campos, un caso contrastado contra la ficha oficial). Es
exactamente lo que evitó aquí dar por buenos los importes intercambiados de
Galicia.

## 3. Hacia un SaaS

La arquitectura ya separa limpiamente **ingesta** (`fetch_sources.py`,
`fetch_documents.py`) → **normalización** (`pipeline.py`) → **clasificación**
(`criterios.py`, `clasificar.py`) → **salida** (`exportar_excel.py`), lo cual
mapea de forma natural a un servicio multi-cliente:

- **Multi-criterio de negocio**: cada cliente define su propio
  `criterios.py` (su propia lista de CPV/keywords y su propio umbral de
  importe) sin tocar el resto del pipeline — ya está desacoplado así en esta
  prueba.
- **La revisión manual se convierte en el producto, no en un cuello de
  botella**: en un SaaS, el paso 8 (revisión individual de ámbito) se
  presenta al cliente como una bandeja de "candidatos a confirmar" con el
  motivo automático ya propuesto (igual que `src/revision_manual.py` aquí),
  y el cliente confirma/descarta con un clic — conservando siempre el motivo,
  como ya hace este pipeline.
- **Un clasificador asistido, no autónomo**: dado el volumen de falsos
  positivos reales encontrados a mano en esta prueba (13 de 40, un tercio),
  un modelo de lenguaje puede proponer la decisión de ámbito con su motivo
  (reutilizando exactamente el formato de `revision_manual.py`), pero la
  decisión final la confirma un humano antes de entrar en el resultado — así
  se evita que un "falso positivo" automático contamine el producto.
- **Multi-tenant de datos**: los ZIP/feeds oficiales son los mismos para
  todos los clientes (dato público compartido); lo que varía por cliente es
  el criterio de filtrado y la revisión. Esto permite compartir el coste de
  ingesta entre todos los clientes y cobrar por la capa de filtrado +
  verificación + extracción de pliegos, que es donde está el valor real de
  este trabajo (como demuestra que el 90 % del esfuerzo de esta prueba fue
  verificación y revisión, no descarga de datos).

**Primer paso concreto y de bajo riesgo para validar la idea de SaaS**: ofrecer
el pipeline ya construido como una suscripción de alertas diarias (§1) para
2-3 clientes piloto con su propio `criterios.py`, antes de invertir en una
interfaz de revisión multi-tenant completa.
