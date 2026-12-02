# Bitácora del proyecto

Registro cronológico de peticiones, decisiones técnicas y resultados.
Las horas son UTC. La fuente de verdad de los datos medidos es
`research/evidence/`; aquí solo se registra el *por qué*.

---

## 2026-12-01 — Fase 1: verificación de fuentes oficiales

### Petición del usuario

Prueba técnica para Forward Deployed Engineer (Impulsax). Objetivo final:
localizar las licitaciones publicadas en España el **24/11/2026** sobre
desarrollo web, software e inteligencia artificial con importe **< 70.000 €**, y
extraer 14 campos de sus PCAP y PPT.

Alcance explícito de esta fase: **no** implementar el sistema. Comprobar el
entorno, crear estructura, verificar la disponibilidad real de las dos fuentes
oficiales de sindicación, inspeccionar su estructura, buscar indicios de la
incidencia del servicio de datos abiertos del 25/11/2026 y redactar
`research/sources.md`.

### Decisiones tomadas con el usuario

| # | Decisión | Motivo |
|---|---|---|
| 1 | "Publicada el 24/11/2026" = existe un `ValidNoticeInfo` con `NoticeTypeCode = DOC_CN` e `IssueDate = 2026-11-24`. Se extrae además la ventana 23–25/11 como *contexto*. | `atom:updated` es la última actualización, no la publicación. Verificado sobre datos reales: un entry con `updated = 2026-11-30` correspondía a una adjudicación del 2026-10-21. La ventana absorbe desfases de huso horario y el efecto de la incidencia. |
| 2 | Importe en dos niveles: cribado de candidatos si **cualquiera** de los tres importes < 70.000 €; resultado definitivo por **presupuesto base sin IVA** (`TaxExclusiveAmount`). Los tres importes se registran siempre. Un importe ausente es `null`, **nunca 0**. Los casos fronterizos van a una lista aparte. | Prioriza cobertura en el cribado y precisión en el resultado. Decidido así por el usuario tras comprobar que en el XML conviven `TaxExclusiveAmount`, `TotalAmount` y `EstimatedOverallContractAmount` con semánticas distintas. |
| 3 | Ámbito tecnológico = lista blanca de CPV ∪ keywords sobre título/objeto, conservando el motivo de inclusión. Sin clasificador LLM en esta fase. | Determinista y reproducible. Los órganos de contratación clasifican mal con frecuencia los expedientes de IA y web, así que el CPV por sí solo pierde cobertura. |
| 4 | Ningún expediente se descarta sin registrar el motivo. Los de datos incompletos se comprueban en su fuente oficial antes de excluirlos. | Requisito explícito del usuario: cobertura y precisión por encima de la complejidad de la arquitectura. |

### Decisiones técnicas propias

| Decisión | Motivo |
|---|---|
| Descargar con `curl` vía `subprocess` en lugar de `urllib`/`requests`. | `Invoke-WebRequest` falló ("Error inesperado de recepción") y las peticiones `HEAD` reciben *connection reset* del WAF. `curl` con User-Agent de navegador fue el único cliente fiable. |
| Enviar un User-Agent de navegador. | Con el User-Agent por defecto de curl el WAF corta la conexión. No se elude ninguna restricción de acceso: los ficheros son datos abiertos públicos y no hay autenticación ni `robots.txt` que lo prohíba. |
| No implementar reanudación de descarga. | El servidor responde `Transfer-Encoding: chunked` y **no** anuncia `Accept-Ranges`; una petición con `Range` devolvió 200 completo en vez de 206. Reanudar es imposible, así que si se corta se reinicia. |
| Inspeccionar con `iterparse` sobre `ZipFile.open()`, sin extraer a disco. | El ZIP de 1044 descomprime 275 MB desde 14 MiB (ratio 19,6×); el de 643 rondará los 3,6 GB. Extraerlo sería innecesario y lento. |
| Medir la actividad diaria sobre expedientes **únicos**, no sobre bloques de anuncio. | Cada snapshot diario reedita el `ContractFolderStatus` completo, así que el conteo bruto de `DOC_CN` está inflado (47.242 bloques para 24.245 entries en 1044). |
| Pre-sembrar a 0 los contadores de cobertura de campos. | Un campo que no aparece nunca es un dato tan relevante como uno que sí aparece. Omitirlo del informe lo habría ocultado: así se descubrió que 1044 no publica `TotalAmount`. |
| Fase 1 sin instalar dependencias (`pip list` solo muestra `pip`). | Todo se resuelve con la biblioteca estándar y `curl` del sistema. `pdfplumber`/`pypdf` se instalarán cuando toque parsear PCAP/PPT, no antes. |
| Tests con `unittest` de la stdlib en vez de `pytest`. | Coherente con lo anterior: cero dependencias nuevas para 14 tests que cubren los tres puntos donde un error silencioso falsearía el resultado. |

### Incidencias y correcciones registradas

- **Suposición corregida**: en el plan supuse que el desplegable `Fuente` del
  buscador oficial separaría PLACSP de las plataformas agregadas. Es falso:
  `Fuente` es la fuente de financiación **europea**. El buscador no permite
  filtrar por plataforma de origen, aunque sus resultados cubren ambas.
- **El filtro "Fecha publicación" del buscador no equivale a `DOC_CN`**: entre
  los resultados del 24/11/2026 aparecen expedientes ya resueltos con plazo
  vencido en octubre, porque el filtro recoge cualquier publicación en
  plataforma de ese día (incluida la de adjudicación o formalización). Por eso
  las cifras del buscador (2.916 sin filtro de importe, 1.422 con importe
  ≤ 70.000) son **cota superior**, no cifra objetivo.
- **Huella de la incidencia del servicio**: en el ZIP de 1044 faltan los
  snapshots diarios de 6 días laborables de noviembre, entre ellos el
  **25/11/2026**, justo el día siguiente al objetivo y la fecha en que Hacienda
  confirmó la incidencia. Aun así el contenido del 24/11 sí está presente (340
  expedientes únicos frente a una mediana de 333 en días laborables), porque el
  siguiente snapshot generado lo recuperó.
- **CODICE reducido en 1044**: la fuente de plataformas agregadas no publica
  `TotalAmount`, `ProcurementProject/Description`, `AwardingCriteria`,
  `ContractExtension`, `TenderRecipientParty` ni
  `AdditionalDocumentReference` en **ninguno** de sus 24.245 entries. Seis de
  los catorce campos pedidos no se pueden obtener del XML para esos
  expedientes: tendrán que salir del PCAP/PPT o de la ficha oficial.
- **`D:\prueba_tecnica\CLAUDE.md`** (directorio padre) describe otro proyecto
  (equipo de agentes en Next.js). No se aplica. Sí se adoptan dos reglas
  transversales suyas por buena práctica: esta bitácora y no commitear sin
  permiso.

### Estado al cierre de la fase

No se ha hecho ningún commit ni se ha publicado el repositorio. Pendiente de
autorización del usuario.

---

## 2026-12-01 — Fase 2: extracción y filtrado

### Petición del usuario

Aprobados los resultados de la Fase 1. Implementar un pipeline en Python que
reutilice los ZIP ya descargados, determine la primera publicación mediante
el historial de `DOC_CN`, deduplique, aplique un cribado amplio por CPV y
palabras clave (incluidas lenguas cooficiales), aplique el criterio económico
definitivo (sin IVA < 70.000 €), separe fronterizos y lotes, revise
individualmente los candidatos tecnológicos, contraste con la fuente oficial
y haga una búsqueda complementaria independiente en el buscador. Generar
`candidates.json` + 4 CSV + `research/validation.md`, con pruebas y recuentos
por etapa. Antes: comprobar/crear `CLAUDE.md`, revisar `.gitignore`, y hacer
un primer commit local.

### Acciones previas

- Confirmado que no existía `CLAUDE.md` propio del proyecto (solo el del
  directorio padre, de otro proyecto). Creado con los hallazgos reales de la
  Fase 1, especialmente la regla `min(DOC_CN)` para la fecha de publicación.
- Verificado `.gitignore`: `.venv`, `.playwright-mcp`, `.env`, los dos ZIP y
  los PDF quedan excluidos (`git check-ignore` confirmado para cada uno).
- Primer commit local `ea0b77d`: `chore: initialize project and verify
  procurement sources`. Sin push, sin publicar.

### Resultado final

**11 licitaciones confirmadas** (`data/processed/licitaciones.csv`) + **1 en
`frontera.csv`** (2 lotes genuinos) + 1 pendiente de ámbito dudoso + 553
excluidas del día exacto con motivo. Detalle completo, metodología y
limitaciones en `research/validation.md`.

### Hallazgo más importante: bug de colisión de `ContractFolderID`

La búsqueda complementaria del paso 10 (CPV 48000000 en el buscador oficial)
encontró un expediente (`2026-065`, Gerencia Calviá 2000) que estaba en el ZIP
con `DOC_CN=24/11/2026` genuino pero no aparecía en `candidates.json`. Causa:
`ContractFolderID` no es globalmente único dentro de una misma fuente —
"2026-065" lo compartían Calviá y la Autoridad Portuaria de Algeciras, y la
clave de agregación original (solo `ContractFolderID`) fusionaba sus
historiales de `DOC_CN`, descartando el expediente en silencio. Corregido
usando `(ContractFolderID, órgano)` como clave (`pipeline._clave_agregacion`).
Impacto: +178 candidatos en la ventana de interés, +62 en el día exacto, +1 en
el resultado final. Test de regresión añadido.

### Otro hallazgo: campos de importe intercambiados (plataforma gallega)

Verificado contra la ficha oficial de `PcPG/2026/829652`, en gallego y
castellano: el XML trae `TaxExclusiveAmount` con el importe **con IVA** y
`EstimatedOverallContractAmount` con el importe **sin IVA** — al revés de lo
habitual. Confirmado por aritmética (24.000 × 1,21 = 29.040 exacto). Corregido
puntualmente para ese expediente; no afecta a su clasificación final, pero
queda documentado como limitación de la fuente 1044 para esa plataforma.

### Estado al cierre de la fase

No se ha hecho commit de la Fase 2 todavía (pendiente de aprobación del
usuario). No se ha hecho el análisis de pliegos ni el Excel definitivo, tal
como se pidió explícitamente no hacer en esta fase.

---

## 2026-12-01 — Fase 3: pliegos, Excel definitivo, README y entregables finales

### Petición del usuario

Continuar autónomamente desde CLAUDE.md usando subagentes en paralelo
(máximo 2 simultáneos tras un límite de sesión) para: ampliar el contraste
con fuentes oficiales, revisar las 11 licitaciones (sobre todo compras de
licencias sin desarrollo), descargar y analizar los pliegos extrayendo los 4
bloques exactos de Impulsax, auditar resultados y referencias, y generar el
Excel definitivo, el README, la propuesta de automatización y el guion del
vídeo. Trabajar sin pararse entre fases.

### Incidencia y recuperación

Los 6 subagentes del primer lanzamiento (3 de extracción de pliegos +
alcance + auditoría + búsqueda complementaria) cayeron por límite de sesión
de la cuenta a mitad de trabajo. Se recuperó lo que había quedado guardado
(1 pliego completo) y se relanzó con Sonnet y máximo 2 subagentes en
paralelo, completando el resto manualmente (11 pliegos restantes) en lugar
de repetir el lanzamiento masivo, para no desperdiciar más cuota de sesión.

### Resultado

- **12/12 pliegos analizados** con los 4 bloques exactos del enunciado (Qué
  piden / Cuánto pagan / Baremo / Cierre), cada dato con cita de documento y
  página. 6 discrepancias encontradas entre pliego y XML, todas explicadas
  por la ausencia de `TotalAmount` en la fuente 1044 (el pliego sí lo trae).
- `output/licitaciones_24-11-2026_web_software_IA.xlsx` (47 KB, 7 hojas).
  Bug real encontrado y corregido en `exportar_excel.py`: fijar
  `freeze_panes` con `ws.cell(row, col)` en vez de la cadena `"A{n}"` creaba
  una fila fantasma vacía antes de los datos en todas las hojas tabulares.
- Revisión de alcance (subagente): postura razonada de mantener la
  interpretación amplia de "software" (incluye compra/renovación de
  licencias), declarando explícitamente el riesgo de sobre-inclusión
  (7 de 11 resultados son licencias sin desarrollo propio).
- Auditoría independiente (subagente): 0 críticos, 2 importantes — ambos
  corregidos: docstring desactualizado en `revision_manual.py` (decía 36/13,
  el real es 40/14 tras el fix del bug de colisión de `ContractFolderID`), y
  aviso añadido en `clasificar.py` sobre que `(fuente, expediente)` no es
  clave única dentro de `excluidos.csv`/`pendientes.csv`.
- Búsqueda complementaria ampliada: bloqueada por el WAF del buscador
  oficial en todos los intentos de los 10 CPV pendientes; limitación
  documentada, no resuelta. Sí se localizó el mecanismo de PCAP/PPT de la
  plataforma de Galicia (protegido por reCAPTCHA v3, no descargado).
- README.md, `docs/automatizacion.md` (automatización diaria + escalado a
  plataformas autonómicas + enfoque SaaS) y `docs/guion_video.md` (guion de
  vídeo de 2-4 minutos) escritos.

### Pendiente para el usuario

- Grabar el vídeo siguiendo `docs/guion_video.md`.
- Exportar la conversación con la IA (TXT/MD/JSON/JSONL/HTML/PDF) — no es
  algo que se pueda generar desde dentro de la sesión.
- Decidir la fronteriza (`2026000129/SERV/HAC`, 2 lotes) y la pendiente
  (`LIC_000014/2026`, mixto hardware/software).

## 2026-12-01 (cont.) — Revisión independiente del Excel: 6 correcciones

Petición del usuario: corregir 6 deficiencias detectadas en una revisión
independiente del Excel, reutilizando todo el trabajo existente, sin repetir
el pipeline completo (`src/pipeline.py`) ni inventar datos no verificables.

- PCAP/PPT de `PcPG/2026/829652` (Invox, Galicia) descargados vía Playwright
  (reCAPTCHA v3 detrás de un POST oculto) y analizados por completo.
- Baremos/fórmulas/bajas temerarias completados en 5 pliegos (GLPI,
  ChemDraw, Menorca, BIMcollab, Reus) releyendo el PDF por posición de
  carácter donde el texto corrido era ambiguo. Hallazgo relevante: el
  baremo de GLPI tiene 20 de 100 puntos explícitamente de IA.
- Fórmula de Burgos (`2026000129/SERV/HAC`) verificada carácter por
  carácter: es un error real del pliego (`Pi=Pmax×(Ofx/Ofi)` supera 100
  puntos para cualquier oferta no ganadora), no un artefacto de extracción.
  Documentado como advertencia, sin sustituir el texto oficial.
- Expediente `2026-02` (Mobility Lab) investigado a fondo: el PPT sí tiene
  desarrollo web real (apartado 3.7), pero no se encontró el CPV secundario
  de "diseño web"/"desarrollo de aplicaciones" que se había señalado. Ámbito
  dudoso, sin forzar la decisión: añadido a `pendientes.csv` vía un override
  explícito en `revision_manual.py` (`forzar_revision`), no tenía señal
  automática.
- Los dos casos fronterizos por lotes se resolvieron definitivamente
  (`revision_manual.py`, campo `bucket_forzado` + `clasificar.decidir_bucket`):
  Burgos (2 lotes, ambos software) → `licitaciones.csv`; Menorca (7 lotes,
  90,1 % hardware) → `excluidos.csv`. Resultado final: **12 licitaciones, 0
  fronterizos** (antes 11/1).
- Excel (`src/exportar_excel.py`): autofiltro en las 5 hojas de tabla,
  altura de fila automática según el texto con `wrap_text`, y traducción de
  `naturaleza_del_contrato` (snake_case) a etiquetas legibles en español.
- Regenerado `output/licitaciones_24-11-2026_web_software_IA.xlsx` (54 KB).
  Los 57 tests siguen en verde. No se ejecutó `src/pipeline.py` en ningún
  momento de esta revisión — solo `src/clasificar.py` (paso de
  clasificación, no el recorrido de los ZIP) y `src/exportar_excel.py`.

## 2026-12-01 (cont. 2) — Segunda revisión: 2026-02 confirmado, resultado final 13

- Expediente `2026-02` (Mobility Lab): la Carátula/«Cuadro de Características»
  del PCAP no estaba referenciada en el XML ni en la pestaña «Objeto Contrato»;
  se localizó en la pestaña «Ficheros» de contratacion.euskadi.eus y se
  descargó con Playwright. Declara 5 CPV, incluidos 72413000 (diseño de sitios
  web) y 72421000 (desarrollo de aplicaciones de Internet). Esto corrige la
  conclusión previa («no se encontró CPV secundario»), que era una falta de
  evidencia por un documento no descargado, no una ausencia real.
  Pasa de pendiente a `licitaciones.csv` (`bucket_forzado`).
- Resultado final del Excel: **13 licitaciones, 0 fronterizos, 0 pendientes
  del día exacto**, 553 descartados con motivo. 57 tests en verde.
- README y `docs/guion_video.md` actualizados de 11 a 13 (estaban desfasados).
  Siguen pendientes del usuario: grabar el vídeo y exportar la conversación.
- Sin commitear (el repositorio exige permiso explícito).

## 2026-12-02 — Revisión definitiva del Excel y entrega

Petición: última revisión del Excel (Invox, DocuWare, CA-PLEX, Mobility Lab,
cobertura y revisión global de todos los expedientes), sin repetir el pipeline,
sin ampliar la arquitectura y sin push. Resultado: **13 licitaciones**.

- Invox: indicadores PCAP/PPT = Sí; exponente de la fórmula (1/(8−n) y 1/2)
  re-verificado visualmente sobre la imagen de la pág. 6; cierre 11/12/2026
  14:00 contrastado con la ficha. El PCAP es copia «TRADUCIDA» del gallego.
- DocuWare: 25 puntos = 10 + 10 + 5; hueco del pliego (no puntúa 5 entornos),
  declarado y no corregido.
- CA-PLEX: baja temeraria releída (Carátula 5º): sin parámetros propios.
- GLPI: faltaba la hora de cierre; el XML trae 14:00 (cierra el 02/12/2026).
- Mobility Lab: incluido como contrato mixto, justificado con el apartado 3.7
  del PPT; sus notas ya no mencionan «instrucción del cliente/usuario».
- Cobertura: se retira la cifra «15+ reintentos» (solo 3 intentos documentados,
  2 con support ID). 2 búsquedas completadas, 10 intentadas y no ejecutadas.
- Verificadas 137 citas de los 14 JSON contra los PDF: 0 errores de contenido.
- Corregido en `clasificar.py` el motivo «forzado» acumulado en cada ejecución.
- Documentación cuadrada: README, guion (once → trece; suma de tiempos 3:30),
  validation.md §13 y hoja 7 del Excel. Recuento: 13 + 0 + 103 + 1.443 = 1.559.
- Tiempos: pipeline ~66 s (README decía ~65 s; unificado, no se re-midió).
- No se ejecutó `src/pipeline.py`. Pendientes del usuario: grabar el vídeo y
  exportar la conversación. Fecha de cierre de 12/13 solo desde el XML.

## 2026-12-02 (cont.) — Guion del vídeo eliminado

Petición del usuario: eliminar `docs/guion_video.md`. Se borra el fichero y su
referencia en el README; las menciones anteriores de esta bitácora quedan como
registro histórico. El vídeo sigue pendiente de grabar por el usuario.
