# Licitaciones del 24/11/2026 — desarrollo web, software e IA, importe < 70.000 €

Prueba técnica para Forward Deployed Engineer (Impulsax). Enunciado oficial:
https://impulsax.es/trabaja-con-nosotros/fde-licitaciones/

> «Saca todas las licitaciones publicadas el 24 de noviembre de 2026 en España
> relacionadas con desarrollo web, software e inteligencia artificial, con un
> importe inferior a 70.000 €.»

## Resultado

**Entregable**: [`output/licitaciones_24-11-2026_web_software_IA.xlsx`](output/licitaciones_24-11-2026_web_software_IA.xlsx)
(7 hojas: Resumen, Licitaciones, Baremo, Frontera y pendientes, Descartados
revisados, Trazabilidad, Cobertura y límites).

| | Cantidad |
|---|---|
| Licitaciones confirmadas | **13** |
| Fronterizas (2 lotes reales, pendiente decisión por lote) | 0 |
| Pendiente del día exacto (ámbito dudoso) | 0 |
| Descartadas del día exacto, con motivo | 553 |
| Candidatos revisados individualmente (no automáticamente) | 40 |
| Verificadas contra su ficha oficial | 14 |
| Documentos (PCAP/PPT/anexos) descargados y comprobados | 42 (14 expedientes) |
| Tests automáticos | 57 |

Las 13 licitaciones, con expediente, título, órgano, fecha, importe, fuente,
motivo, enlace y disponibilidad de PCAP/PPT: ver hoja *2. Licitaciones* del
Excel o `data/processed/licitaciones.csv`.

## Metodología (resumen — el detalle completo está en `research/`)

1. **Fuentes**: las dos sindicaciones oficiales de datos abiertos de la
   PLACSP en formato Atom/XML (CODICE) para noviembre de 2026 — perfiles del
   contratante (643) y plataformas autonómicas agregadas (1044). Verificadas
   con firma, CRC y SHA-256 (`research/sources.md`).
2. **Fecha de publicación**: nunca `atom:updated` (es la última
   actualización) ni un `DOC_CN` cualquiera (un expediente acumula uno por
   cada republicación). Se usa `min(IssueDate)` de todos los bloques
   `ValidNoticeInfo[NoticeTypeCode=DOC_CN]` del expediente, agregando el
   historial completo del mes. Regla verificada contra fichas oficiales
   reales (`CLAUDE.md`, `research/validation.md` §2).
3. **Deduplicación**: entre las dos fuentes por (expediente, órgano); dentro
   de una misma fuente igual, porque el número de expediente **no es
   globalmente único** (bug real encontrado y corregido: dos entidades
   distintas compartían el código "2026-065" — `research/validation.md` §3.2).
4. **Cribado**: lista blanca de CPV (divisiones 48/72/73) ∪ keywords en
   castellano, catalán/valenciano, gallego y euskera (`src/criterios.py`).
5. **Importe**: criterio definitivo = presupuesto sin IVA estrictamente
   < 70.000 €. Un importe ausente nunca se trata como 0. Expedientes con 2 o
   más lotes reales se separan para revisión por lote.
6. **Revisión individual**: los 40 candidatos del día exacto con señal
   automática de ámbito se revisaron uno a uno, leyendo título/objeto/pliego
   — un CPV tecnológico no incluye automáticamente, ni uno inapropiado
   excluye (`src/revision_manual.py`). 13 descartados como falsos positivos
   documentados (p. ej. "inteligencia comercial" ≠ inteligencia artificial)
   y 1 excluido por lotes (Menorca: el software es el 9,9 % del importe).
   Mobility Lab (`2026-02`) no tenía señal automática y se incluyó tras la
   revisión forzada como contrato mixto comunicación + desarrollo web
   (PPT apartado 3.7).
7. **Verificación oficial**: 14 expedientes contrastados uno a uno contra su
   ficha oficial (PLACSP o la plataforma autonómica) vía navegador.
8. **Búsqueda complementaria**: además de verificar lo ya conocido, se buscó
   en el buscador oficial por CPV para encontrar licitaciones ausentes del
   ZIP. Encontró el bug del punto 3 antes de que ningún test lo detectara.
9. **Pliegos**: descarga de PCAP/PPT con verificación de `DocumentHash`
   cuando la fuente lo publica, y extracción de los 4 bloques exactos del
   enunciado (*Qué piden / Cuánto pagan / Baremo / Cierre*) con cita de
   documento y página en cada dato extraído.
10. **Auditoría independiente**: revisión escéptica de cifras y coherencia
    de todo lo anterior antes de cerrar el resultado
    (`research/evidence/auditoria_fase3.json`).

## Reproducir

```powershell
.venv\Scripts\python.exe src\fetch_sources.py          # descarga los 2 ZIP oficiales (~29 min)
.venv\Scripts\python.exe src\pipeline.py                # agrega el historial, ~66 s
.venv\Scripts\python.exe src\clasificar.py              # clasifica en los 4 CSV
.venv\Scripts\python.exe src\fetch_documents.py         # descarga PCAP/PPT de los candidatos
.venv\Scripts\python.exe src\exportar_excel.py          # genera el Excel final
.venv\Scripts\python.exe -m unittest discover -s tests -v   # 57 tests
```

Ninguna dependencia nueva hasta que hizo falta de verdad: `pypdf`,
`pdfplumber` y `openpyxl` se instalaron solo al llegar a la extracción de
pliegos y la generación del Excel, no antes.

## Estructura del repositorio

```
CLAUDE.md                    # decisiones de criterio y hallazgos, actualizado por fase
docs/BITACORA.md             # bitácora cronológica de peticiones y decisiones
research/
  sources.md                 # informe Fase 1: fuentes, estructura XML, campos
  validation.md              # informe Fase 2: pipeline, bugs encontrados, pruebas
  evidence/                  # evidencia cruda de cada comprobación (JSON/CSV)
  samples/                   # entries XML completos de ejemplo
src/
  fetch_sources.py           # descarga y verifica los 2 ZIP oficiales
  inspect_sources.py         # inspección/estadísticas de la Fase 1
  pipeline.py                # agregación del historial por expediente (Fase 2)
  criterios.py                # lista blanca CPV + keywords + clasificación de importe
  revision_manual.py         # revisión individual documentada de los 40 candidatos
  clasificar.py              # clasificación final en los 4 CSV
  fetch_documents.py         # descarga de PCAP/PPT/anexos
  pdf_text.py                # extracción de texto de pliegos con nº de página
  exportar_excel.py          # genera el Excel final
tests/                       # 57 tests (stdlib unittest, sin dependencias)
data/
  raw/                       # los 2 ZIP (ignorado por git, reproducible)
  documents/                 # PCAP/PPT/anexos descargados (ignorado por git)
  processed/                 # candidates.json + 4 CSV + pliegos/*.json (versionado)
output/
  licitaciones_24-11-2026_web_software_IA.xlsx   # el entregable
docs/
  automatizacion.md          # propuesta de automatización diaria y escalado
  guion_video.md             # guion del vídeo explicativo (2-4 min)
```

## Limitaciones declaradas (no se afirma cobertura completa sin evidencia)

- Búsqueda complementaria: 2 búsquedas por CPV completadas; 10 más
  intentadas y no ejecutadas (el WAF del buscador oficial bloqueó todos los
  accesos al formulario; solo 3 intentos quedaron registrados). Se cuentan
  como intentadas, no como cobertura.
- Las keywords de ámbito no son exhaustivas en ningún idioma.
- La fuente 1044 no publica importe con IVA, criterios de adjudicación,
  prórrogas ni lugar de presentación en el XML — se completan con el pliego
  cuando existe.
- La fecha y hora de cierre de 12 de las 13 licitaciones proceden del XML
  (4 coherentes con el plazo del pliego); solo Invox se contrastó con la
  ficha oficial. GLPI (`8004330008-2026-0011604`) cierra el 02/12/2026 a las
  14:00.
- Defectos de los propios pliegos, reproducidos sin corregir: DocuWare no
  puntúa exactamente 5 entornos on-premise; la fórmula de precio de Burgos
  da más de 100 puntos a las ofertas no ganadoras; el PCAP de Invox es una
  copia «traducida» del original gallego.
- No se puede garantizar que no exista alguna otra colisión de número de
  expediente no descubierta por la búsqueda complementaria, aunque el fix
  aplicado es estructural.

Detalle completo en `research/validation.md` §9 y en la hoja *7. Cobertura y
límites* del Excel.
