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
