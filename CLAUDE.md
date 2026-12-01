# CLAUDE.md — Prueba técnica FDE (Impulsax)

Instrucciones y decisiones de **este proyecto**. El `CLAUDE.md` del directorio
padre (`D:\prueba_tecnica\CLAUDE.md`) pertenece a otro proyecto (un equipo de
agentes en Next.js) y **no aplica aquí**.

## Objetivo

Enunciado oficial, literal:

> «Saca todas las licitaciones publicadas el 24 de noviembre de 2026 en España
> relacionadas con desarrollo web, software e inteligencia artificial, con un
> importe inferior a 70.000 €.»

Fuente: https://impulsax.es/trabaja-con-nosotros/fde-licitaciones/

### Los cuatro bloques exactos que hay que extraer de cada PCAP/PPT

Literal del enunciado. **Respetar estos nombres y este agrupamiento**; no
reorganizar los campos por cuenta propia:

1. **Qué piden**: objeto y trabajos, en 3-4 líneas.
2. **Cuánto pagan**: importe sin y con IVA, duración, prórrogas y forma de pago.
3. **Baremo**: tabla `criterio | puntos | cómo se calcula`, incluyendo la fórmula
   del precio y el criterio de anormalidad / baja temeraria.
4. **Cierre**: fecha y hora exacta, y dónde se presenta.

Más, por licitación, los **datos básicos**: número de expediente, órgano de
contratación, título y enlace directo.

### Entregables que pide el enunciado

- Resultado del reto en un archivo (PDF, Excel o MD), máx. 10 MB.
- Vídeo explicativo de **2 a 4 minutos**: metodología, filtrado, acceso a los
  PCAP y herramientas usadas.
- Conversación con la IA exportada (TXT, MD, JSON, JSONL, HTML o PDF, máx. 15 MB).
- Respuesta escrita (mín. 100 caracteres) sobre cómo automatizarlo a diario y
  cómo escalarlo a las plataformas autonómicas / enfoque SaaS.

## Entorno

Windows 11 Pro, Python 3.13.17 en `.venv`, Git, Playwright MCP, Context7 MCP.
`.venv` se mantiene con **cero dependencias instaladas** hasta que una fase las
necesite de verdad (`pip list` solo muestra `pip` al cierre de la Fase 1).

## Fuentes de datos

Dos sindicaciones oficiales de datos abiertos de la PLACSP, en formato Atom/XML
con estructura CODICE:

- **643** — `licitacionesPerfilesContratanteCompleto3_202611.zip`
  (perfiles del contratante alojados en PLACSP). 191.929.970 B, SHA-256
  `37f6ba6f65c2dcba9e04c4d7b9f9f14004473f3469912369c9d6d749cb0a9727`.
- **1044** — `PlataformasAgregadasSinMenores_202611.zip`
  (plataformas autonómicas agregadas). 14.049.396 B, SHA-256
  `e5289439fe3192c7f4dee2f2f17ecbef9493af1938c425b95f7bce9dd2883087`.

Patrón de URL: `https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_<id>/<nombre>_AAAAMM.zip`.
El ZIP de diciembre (`_202612`) no existía aún a fecha de la Fase 1 (soft-404).
Ambas fuentes se regeneran a diario a las 05:00 UTC+1: los SHA-256 anteriores
identifican la versión exacta usada en esta prueba, no se repetirán en una
descarga futura.

El Ministerio confirmó una incidencia en el servicio de datos abiertos el
25/11/2026. Evidencia medible: faltan snapshots diarios de días laborables
(643: 16, 18, **24 y 25** de noviembre; 1044: 2, 9, 16, 19, **25** y 30). Pese a
ello el contenido del 24/11 está presente en ambas fuentes porque el siguiente
snapshot generado lo recupera — verificado en `research/sources.md` §2.4 y §5.

## Decisión crítica: cómo se determina la fecha de publicación inicial

**Nunca usar `atom:entry/updated`.** Es la última actualización del expediente,
no su publicación. Verificado: un entry con `updated = 2026-11-30` correspondía
a una adjudicación del 2026-10-21.

**Tampoco usar un `IssueDate` cualquiera de un bloque `DOC_CN`.** Un expediente
acumula **un bloque `ValidNoticeInfo` por cada vez que se re-publica** ese tipo
de anuncio (por ejemplo, una rectificación). Caso real verificado contra la
ficha oficial — expediente `1223/2026` (Ayuntamiento de Galdakao, fuente 1044):

| Snapshot del ZIP | Bloques `DOC_CN` que trae |
|---|---|
| `..._20261121_030041.atom` | `2026-11-20` |
| `..._20261126_030048_2.atom` | `2026-11-20` **y** `2026-11-24` |

Su ficha oficial dice literalmente «Fecha de la primera publicación 20/11/2026
12:20» y «Fecha de la última publicación 24/11/2026 14:21». Tomar cualquier
`DOC_CN` lo habría contado como publicado el 24/11, que es **falso**.

**Regla correcta**, implementada en `src/inspect_sources.py` y reutilizada en
Fase 2:

```
fecha_publicacion_inicial(expediente) =
    min( IssueDate )
    para todo cac-place-ext:ValidNoticeInfo
    con cbc-place-ext:NoticeTypeCode = "DOC_CN"
    agregando TODOS los snapshots del mes del expediente
```

Ruta completa:
`cac-place-ext:ContractFolderStatus/cac-place-ext:ValidNoticeInfo[NoticeTypeCode=DOC_CN]/AdditionalPublicationStatus/AdditionalPublicationDocumentReference/cbc:IssueDate`.

Impacto cuantificado: la regla ingenua («algún `DOC_CN` el 24/11») daba 340
expedientes en la fuente 1044; la regla correcta da 147. **193 expedientes de
más, un 57 % de sobre-conteo evitado.** Riesgo residual documentado: si la
publicación inicial fuera anterior al mes del ZIP y el último snapshot no
arrastrase la historia completa, el mínimo saldría alto — por eso el resultado
definitivo se verifica expediente a expediente contra la fuente oficial, nunca
solo contra el XML.

## Otras decisiones de criterio (acordadas con el usuario)

1. **Ventana de fechas**: resultado oficial = primera publicación `DOC_CN` el
   24/11/2026 exacto. Se registra también la ventana 23–25/11 como contexto.
2. **Importe en dos niveles**: cribado amplio si *cualquiera* de los tres
   importes (`TaxExclusiveAmount`, `TotalAmount`, `EstimatedOverallContractAmount`)
   < 70.000 € o está ausente; resultado definitivo = `TaxExclusiveAmount`
   **estrictamente** < 70.000 €. Los tres importes se registran siempre. Un
   importe ausente es `null`, **nunca 0**. Semántica confirmada por aritmética:
   `TotalAmount` = presupuesto base **con** IVA (verificado: 10.029,15 × 1,21 =
   12.135,27 exacto en un registro real).
3. **Ámbito tecnológico**: lista blanca de CPV (divisiones 48/72/73) ∪ keywords
   en título/objeto, con motivo de inclusión registrado. Revisión manual
   obligatoria de todo candidato — un CPV tecnológico no incluye
   automáticamente (falso positivo real: `PAS 05 - 2026`, CPV división 73 pero
   objeto de asesoría en sostenibilidad urbana) ni un CPV no-tecnológico excluye
   automáticamente.
4. **Trazabilidad**: todo expediente evaluado conserva su motivo de inclusión,
   exclusión o clasificación pendiente. Nada se descarta en silencio.

## Limitaciones de las fuentes (no intentar corregirlas en el código)

- La fuente 1044 tiene CODICE reducido: `TotalAmount`,
  `ProcurementProject/Description`, `AwardingCriteria`, `ContractExtension`,
  `TenderRecipientParty` y `AdditionalDocumentReference` están al 0 % en sus
  24.245 entries. Para esos expedientes esos campos solo pueden salir del
  PCAP/PPT o de la ficha oficial autonómica.
- `ProcurementProject/Description` está al 0 % en **ambas** fuentes.
- Tres de los 14 campos pedidos (forma de pago, criterio de baja temeraria,
  detalle de puntuación/fórmulas) no existen en ningún XML: solo en el PCAP.
- El buscador oficial de PLACSP no permite aislar el anuncio `DOC_CN`: su
  filtro de fecha de publicación mezcla todos los tipos de anuncio (se
  comprobó que incluye adjudicaciones y formalizaciones de expedientes ya
  resueltos). Sus cifras son cota superior, no cifra objetivo.
- El desplegable "Fuente" del buscador es la fuente de **financiación europea**,
  no el origen PLACSP/plataforma autonómica.
- No hay `Accept-Ranges` en los ZIP (descarga no reanudable) y el `HEAD` recibe
  *connection reset* del WAF; usar siempre `curl` con User-Agent de navegador.

## Working agreements

- Reutilizar los ZIP y la evidencia ya generados en `research/evidence/` —no
  volver a descargar ni re-investigar lo ya verificado.
- Instalar dependencias solo cuando una fase las necesite de verdad (p. ej.
  `pypdf`/`pdfplumber` llegarán en la fase de extracción de PCAP/PPT, no antes).
- Cada paso del pipeline escribe su salida en un fichero auditable
  (`data/processed/`, `research/evidence/`) con el motivo de cada decisión.
- Validar con Playwright contra la fuente oficial antes de dar nada por
  confirmado; nunca fiarse solo del XML para el resultado final.
- No commitear ni publicar el repositorio sin permiso explícito.
- Registrar peticiones, decisiones y resultados en `docs/BITACORA.md`.

## Documentación del proyecto

- `research/sources.md` — informe completo de la Fase 1 (fuentes, estructura
  XML, campos, incidencias, limitaciones, estrategia).
- `docs/BITACORA.md` — bitácora cronológica de decisiones.
- `src/criterios.py` — lista blanca CPV/keywords y clasificación de importe,
  reutilizable en todas las fases.
