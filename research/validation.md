# Fase 2 — Extracción, filtrado y validación

**Objetivo**: un listado fiable, auditable y reproducible de licitaciones candidatas
al reto de Impulsax, a partir de las fuentes ya verificadas en la Fase 1.

Fecha de ejecución: **2026-12-01**, de 11:40 a 12:30 UTC aprox. (continuación de la
misma sesión de la Fase 1). Reutiliza los ZIP ya descargados en `data/raw/`; no se
ha vuelto a descargar nada.

---

## 1. Pipeline implementado

| Fichero | Qué hace |
|---|---|
| `src/pipeline.py` | Recorre los dos ZIP en streaming, extrae el dossier completo de cada entry (`extraer_entry`), agrega el historial por expediente a lo largo de **todos** los snapshots del mes (`agregar_desde_dossiers`), deduplica entre fuentes (`deduplicar`) y calcula las señales automáticas de ámbito/importe (`anotar_senales`). Salida: `data/processed/candidates.json`. |
| `src/criterios.py` | Lista blanca de CPV + diccionario de keywords (castellano y las tres lenguas cooficiales con más peso en contratación autonómica: catalán/valenciano, gallego, euskera) + clasificación de importe en incluido/frontera/excluido. |
| `src/revision_manual.py` | Revisión individual, expediente por expediente, de los 40 candidatos del día objetivo con señal automática de ámbito. Cada entrada documenta el motivo. |
| `src/clasificar.py` | Combina `candidates.json` + `revision_manual.py` y produce los 4 CSV finales con el motivo de cada decisión. |
| `tests/test_pipeline.py` | 41 tests (57 en total con los de la Fase 1) sobre primera publicación, deduplicación, importes, CPV/keywords y lotes. |

Ninguna dependencia nueva: todo con la biblioteca estándar.

---

## 2. Primera publicación frente a rectificaciones

Regla (heredada y verificada en la Fase 1, reimplementada en `pipeline.py`):

```
fecha_publicacion_inicial(expediente) =
    min(IssueDate) de todos los ValidNoticeInfo[NoticeTypeCode=DOC_CN]
    del expediente, agregando TODOS los snapshots del mes.
```

Se agregó el historial completo de los 60.554 entries de la fuente 643 y los
24.245 de la 1044 (no solo los del día objetivo), exactamente como pide el
enunciado ("conserva el historial necesario para identificar la primera
publicación").

### Posibles publicaciones anteriores al mes analizado

El ZIP solo cubre noviembre de 2026; si la publicación inicial real de un
expediente fuera de octubre o antes, y esa historia no se arrastrara en los
snapshots de noviembre, el `min()` calculado aquí saldría artificialmente alto
y el expediente se contaría como "nuevo" cuando no lo es. Esto **no es
hipotético**: es exactamente lo que ocurrió con el expediente `1223/2026`
verificado en la Fase 1 (su primera publicación real, 20/11, sí estaba
representada dentro del propio noviembre).

Por eso, para **todos** los candidatos que terminaron en `licitaciones.csv` o
`frontera.csv` se hizo la verificación adicional del paso 9 (ver §6): la ficha
oficial de cada uno muestra explícitamente la fecha de publicación del
"Anuncio de Licitación", y en los 14 casos verificados **ninguno** mostró una
fecha anterior a la que calculamos. Es la comprobación que cierra el riesgo
residual, no una suposición.

---

## 3. Deduplicación — y un hallazgo importante

### 3.1 Entre fuentes (643 vs 1044)

Clave: `(ContractFolderID normalizado, órgano normalizado)`. Resultado:
**0 duplicados** en los 1.559 candidatos de la ventana 23-25/11. Las dos
fuentes son disjuntas (coherente con que 1044 agrega plataformas autonómicas
que no republican en PLACSP).

### 3.2 Dentro de una misma fuente — bug real encontrado y corregido

**`ContractFolderID` no es globalmente único dentro de una misma fuente.**
Descubierto durante la búsqueda complementaria del paso 10 (§5): el código
`"2026-065"` lo usan a la vez **Gerencia Calviá 2000** (DOC_CN 2026-11-24) y la
**Presidencia de la Autoridad Portuaria de la Bahía de Algeciras**
(DOC_CN 2026-08-25), ambos en la fuente 643.

La primera versión del pipeline usaba `ContractFolderID` solo como clave de
agregación. Esto fusionaba el historial de `DOC_CN` de los dos organismos: el
`min()` resultante (agosto) sacaba al expediente de Calviá de la ventana de
interés **y desaparecía en silencio de `candidates.json`**, sin ningún error
ni aviso.

**Corrección**: la clave de agregación pasó a ser `(ContractFolderID, órgano)`
(`pipeline._clave_agregacion`), igual que ya se usaba para la deduplicación
entre fuentes. Impacto medido de la corrección:

| | Antes del fix | Después del fix |
|---|---|---|
| Expedientes distintos en fuente 643 | 36.145 | **39.374** (+3.229) |
| Candidatos en la ventana 23-25/11 | 1.381 | **1.559** (+178) |
| Candidatos del día exacto 24/11 | 504 | **566** (+62) |
| Licitaciones del resultado final | 10 | **11** |

El expediente recuperado que entra en el resultado final es `2026-065`
(Gerencia Calviá 2000, SaaS de RRHH, 60.450,00 €) — ver §7. Test de regresión:
`tests/test_pipeline.py::TestPrimeraPublicacionFrenteARectificaciones::test_mismo_expediente_organo_distinto_no_fusiona_historiales`.

---

## 4. Criterio económico

Decisión acordada: **criterio definitivo = presupuesto sin IVA estrictamente
inferior a 70.000 €**. Se conservan siempre los tres importes
(`importe_sin_iva`, `importe_con_iva`, `valor_estimado`); un importe ausente es
`null`, nunca 0 (`src/criterios.py::clasificar_importe`, con tests específicos
en `TestImportesAusentes`).

Franja fronteriza 65.000-70.000 € y cualquier importe ausente se clasifican
como `frontera`, no `incluido` — decisión conservadora acordada en la Fase 1.

### Hallazgo: campos de importe intercambiados en un origen autonómico

Verificado contra la ficha oficial del expediente `PcPG/2026/829652`
(Instituto de Medicina Legal de Galicia, vía `contratosdegalicia.gal`), en
gallego **y** en castellano:

> «Orzamento base de licitación: **29.040,00 con IVA**» / «Valor estimado:
> **24.000,00 sin IVA**»

Pero el XML trae `TaxExclusiveAmount=29040.0` y
`EstimatedOverallContractAmount=24000.0` — **justo al revés** de lo que el
nombre del campo indica. Comprobación aritmética: 24.000 × 1,21 = 29.040,00
exacto. Se corrigió este registro concreto con los valores reales (documentado
en `revision_manual.REVISION[("1044","PcPG/2026/829652")]["correccion_importe"]`);
no cambia su clasificación final (ambos importes están muy por debajo de
70.000 €), pero es una limitación real de cómo esta plataforma gallega exporta
sus datos a la sindicación 1044. Se comprobaron también 5 expedientes
catalanes y 2 vascos con el mismo patrón de verificación, y **todos**
coincidieron exactamente con su XML — no parece un problema de toda la fuente
1044, sino específico de esta plataforma.

### Lotes

Se extraen los importes y CPV propios de cada lote (`cac:ProcurementProjectLot`).
Regla: solo **2 o más lotes reales** se separan a `frontera.csv` para revisión
por lote, nunca se aplica sin más el agregado. Un único "lote 0" que envuelve
el contrato entero (verificado en `PcPG/2026/829652`: el XML traía un bloque de
lote, pero la ficha oficial dice literalmente "Nº lotes: \_", es decir,
ninguno) **no** cuenta como separación real — ver
`tests/test_pipeline.py::TestExpedientesConLotes`.

---

## 5. Búsqueda inicial amplia: CPV, keywords, idiomas cooficiales

`src/criterios.py::motivos_ambito` combina:
- **CPV**: lista blanca de divisiones 48 (software), 72 (servicios TI) y 73
  (I+D), más 9 códigos destacados documentados con su significado.
- **Keywords**: ~30 patrones en castellano, catalán/valenciano, gallego y
  euskera (IA, machine learning, web, software, aplicación, digitalización,
  ciberseguridad, API, cloud, ERP/CRM/SaaS, sede electrónica...). Cobertura
  razonada, no exhaustiva — documentado como limitación en §9.
- **Importes**: nunca determinan el ámbito, solo el importe.
- **Casos con información incompleta**: el título está presente en el 100 %
  de los entries de las dos fuentes (verificado en la Fase 1), así que la
  ausencia de señal de ámbito nunca se debe a un dato que falta — es una
  decisión defendible, documentada por expediente, no un descarte silencioso
  de datos incompletos.

---

## 6. Revisión individual de los candidatos tecnológicos (paso 8)

**Regla explícita del enunciado**: un CPV tecnológico no incluye
automáticamente, y un CPV poco apropiado no excluye automáticamente.

Se revisaron **individualmente, leyendo título/objeto/lotes de cada uno**, los
**40 candidatos del día exacto 24/11/2026 con señal automática de ámbito**
(`src/revision_manual.py`, 566 candidatos del día objetivo en total, de los
cuales 40 tuvieron CPV o keyword). De ellos:

- **25 confirmados como ámbito tecnológico real** (software, SaaS, IA,
  ciberseguridad, plataformas digitales...).
- **13 descartados como falsos positivos**, con motivo explícito. Ejemplos
  reales:
  - `2026_052` — CPV división 72 genérico, pero es un sistema BMS de control
    de edificio (automatización de instalaciones, no software/web/IA).
  - `C51260826003` — la keyword "aplicación" matcheó en el sentido de
    "aplicación de criterios normativos" (barreras de carretera), no software.
  - `PSS/2026/0000104435` — "inteligencia comercial" es inteligencia de
    mercado/promoción de inversiones, no inteligencia artificial.
  - `PAS 05 - 2026` — ya identificado como falso positivo en la Fase 1
    (asistencia técnica en sostenibilidad urbana, CPV división 73 genérico).
  - `S-04790-2026` — la ficha oficial reveló que el único CPV real es
    "Proveedor de servicios de Internet"; el "Firewall" del título es una
    característica del servicio de conectividad, no un proyecto propio de
    ciberseguridad/software. **Decisión corregida** tras la verificación
    oficial (inicialmente marcado `True` por el título, corregido a `False`
    al ver el CPV real).
  - `006_26001948` y `PR-2027-50` — keywords ("desenvolupament", "portal")
    que se refieren al desarrollo/celebración de eventos o a un portal de
    destino ya existente, no a desarrollo de software.
- **2 dudosos** (`ambito_confirmado = None`), llevados a `pendientes.csv` sin
  forzar la decisión:
  - `Serv.-2026/006` — CPV específico 72413000 (diseño de sitios web) pero el
    título no lo confirma explícitamente (no afecta al resultado: ya excluido
    por importe).
  - `LIC_000014/2026` — contrato de 7 lotes dominado por hardware
    (ordenadores, monitores, red) con una única licencia de software AutoCAD
    LT incidental; no se fuerza si el componente de software basta para
    incluir el conjunto.

Los candidatos del día exacto cuyo importe ya los excluye (≥ 70.000 €, sin
ambigüedad) **no** se verificaron oficialmente uno a uno más allá de leer su
texto, porque el importe ya es la razón suficiente de exclusión,
independientemente del ámbito.

---

## 7. Contraste con la fuente oficial (paso 9)

Evidencia completa: `research/evidence/verificacion_oficial_fase2.json`.

**14 expedientes verificados** contra su ficha oficial (PLACSP o la plataforma
autonómica correspondiente: `contractaciopublica.cat`, `contratacion.euskadi.eus`,
`contratosdegalicia.gal`): los 12 candidatos que acabaron en `licitaciones.csv`
o `frontera.csv`, más `S-04790-2026` (para resolver la duda de ámbito) y el caso
ya descrito de importes intercambiados.

**14/14 con fecha de publicación del Anuncio de Licitación = 24/11/2026
confirmada.** 13/14 con presupuesto sin IVA exacto al del XML; 1/14
(`PcPG/2026/829652`) con la discrepancia de §4, corregida.

---

## 8. Búsqueda complementaria independiente en el buscador oficial (paso 10)

Herramienta: Playwright, navegación de solo lectura. **No se limitó a
verificar expedientes ya conocidos**: el objetivo explícito era descubrir
licitaciones ausentes de los ZIP.

### Filtros probados

| Filtro | Resultado | Hallazgo |
|---|---|---|
| Fecha publicación 24/11/2026 + CPV `72413000` (diseño web) + importe ≤ 70.000 | **0 resultados** | Ningún expediente adicional con ese CPV específico ese día. |
| Fecha publicación 24/11/2026 + CPV `48000000` (paquetes de software) + importe ≤ 70.000 | **59 resultados**, 3 páginas, extraídas por completo | Ver abajo. |

### Lo que reveló la búsqueda por CPV 48000000

De los 59 resultados, **7 ya estaban** en `licitaciones.csv`/`frontera.csv`
(`LIC_000014/2026`, `2026/CO_SSUM/0046`, `PcPG/2026/829652`,
`2026CONTRA000112`, `8004330008-2026-0011604`, `914787/26`,
`CONMIX-0310/2026`) — coherencia confirmada.

De los no reconocidos, se investigaron dos a fondo buscándolos directamente en
los ZIP crudos, con importancia creciente:

1. **`50/2026-8044F`** (Ayto. de Leioa, licencia de software de backups,
   5.418,90 €): **sí está en el ZIP** de la fuente 1044, pero con
   `DOC_CN = 2026-11-10`, no 24/11. El filtro del buscador lo recoge por
   "fecha publicación" en el sentido amplio ya documentado en la Fase 1 (mezcla
   tipos de anuncio); nuestra regla de primera publicación lo excluye
   **correctamente**. **No** es un hueco de cobertura: es la confirmación de
   que la limitación del buscador (§2.5 de la Fase 1) es real y nuestro
   criterio es más preciso.

2. **`2026-065`** (Gerencia Calviá 2000, SaaS de RRHH, 60.450,00 €): **sí está
   en el ZIP** de la fuente 643, con `DOC_CN = 2026-11-24` genuino — pero
   **no aparecía** en `candidates.json`. Investigado a fondo: es el bug de
   colisión de `ContractFolderID` descrito en §3.2. Corregido en el pipeline;
   el expediente pasa a formar parte del resultado final. **Esta búsqueda
   complementaria fue la que encontró el bug**, antes de que ningún test lo
   detectara — es la prueba de por qué el enunciado pide una búsqueda
   independiente, no solo verificar lo ya conocido.

El resto de los 59 resultados no identificados (`SA-2027-95`, `SA-2027-104`,
`0617/2026`, `E26-0161`, `2026/55-2863`, `E26-0163`, `248/2026`, `C2026-00056`,
`2610MS03`, `2026/000034322`, `1322/2026`) tienen estado `Resuelta`/`Adjudicada`
y fechas de presentación muy anteriores a noviembre — consistentes con ser
adjudicaciones/formalizaciones de contratos **antiguos** publicadas ese día, no
licitaciones nuevas. No se verificaron uno a uno en el ZIP por tiempo, pero su
patrón es el mismo que el de `50/2026-8044F`: coherente con la limitación ya
documentada del buscador, no con huecos de cobertura.

### Cobertura de esta búsqueda complementaria — limitación explícita

Solo se probaron 2 combinaciones de filtro (un CPV destacado y una división
genérica), de las ~12 relevantes posibles (9 CPV destacados + 3 divisiones).
**No es una re-derivación exhaustiva del resultado por otra vía**: es una
comprobación acotada y documentada, suficiente para encontrar el bug real de
§3.2, pero no se puede afirmar con esto que no queden más huecos de cobertura.
Ver limitaciones (§9).

### Bloqueos de acceso

Ninguna plataforma bloqueó el acceso durante esta fase. Las tres plataformas
autonómicas usadas (Cataluña, Euskadi, Galicia) respondieron sin restricción
en todas las consultas de solo lectura realizadas.

---

## 9. Limitaciones de cobertura (ninguna cobertura se afirma completa sin evidencia)

- **La búsqueda complementaria del paso 10 fue acotada** (2 filtros CPV de los
  ~12 posibles). Puede haber expedientes con CPV destacados no probados
  (p. ej. `72212224`, `72212218`, `72262000`, `72267000`, `72500000`,
  `72590000`, `73000000`) que no se cruzaron contra el buscador.
- **Las keywords no son exhaustivas en ningún idioma**, castellano incluido.
  Un expediente redactado de forma muy indirecta podría no matchear ninguna.
- **El riesgo de publicación anterior al mes** (§2) se cerró para los 14
  expedientes verificados oficialmente, pero no para el resto de los 566
  candidatos del día objetivo que no llegaron a `licitaciones.csv`/`frontera.csv`
  (no se verificaron uno a uno porque ya estaban excluidos por ámbito o
  importe, con razón suficiente e independiente de la fecha).
- **El bug de colisión de `ContractFolderID` (§3.2) se corrigió para el caso
  descubierto**, pero no se puede garantizar que no exista alguna otra
  colisión no detectada que aún no haya sido encontrada por una búsqueda
  complementaria adicional. El fix es estructural (afecta a toda la
  agregación, no solo al caso encontrado), así que cualquier otra colisión
  del mismo tipo ya está corregida — lo que no se puede garantizar es que
  **todas** las colisiones existentes se hayan usado como caso de prueba.
- **La fuente 1044 tiene CODICE reducido** (documentado en la Fase 1):
  `TotalAmount`, `AwardingCriteria`, `ContractExtension`,
  `TenderRecipientParty`, `AdditionalDocumentReference` están al 0 % en sus
  entries. Para los candidatos de esta fuente, esos campos solo podrán
  completarse con el PCAP/PPT (fase siguiente, no realizada aún).
- **No se ha hecho el análisis de los pliegos (PCAP/PPT) ni el Excel
  definitivo**, tal como se pidió explícitamente no hacer en esta fase.

---

## 10. Pruebas implementadas (paso 15)

`tests/test_pipeline.py`, 41 tests nuevos (57 en total con la Fase 1):

| Grupo | Qué verifica |
|---|---|
| `TestPrimeraPublicacionFrenteARectificaciones` | min(DOC_CN) correcto con rectificaciones, orden de llegada, `updated` ignorado, otros tipos de anuncio no cuentan, **y el bug de colisión de ContractFolderID (regresión)**. |
| `TestDeduplicacion` | mismo expediente+órgano entre fuentes se marca duplicado; distinto órgano no se fusiona; normalización de mayúsculas/espacios. |
| `TestLimiteEconomicoEstricto` | 70.000,00 exacto NO se incluye; la franja fronteriza 65-70k se separa aunque cumpliría el criterio estricto. |
| `TestImportesAusentes` | un importe ausente nunca es 0; con todos ausentes o solo uno presente por debajo, el resultado es `frontera`, no `incluido`. |
| `TestFiltradoCpvYKeywords` | CPV destacado y división genérica; keyword en castellano, catalán, gallego y euskera; sin CPV ni keyword no matchea; caso de falso positivo documentado. |
| `TestExpedientesConLotes` | sin lotes no se separa; 1 lote (pseudo-lote) no se separa; ≥2 lotes sí; lote con CPV propio se suma al ámbito; importe excluido con lotes va directo a excluidos. |
| `TestDecisionDeBucket` | las 7 ramas de `decidir_bucket` en `src/clasificar.py`. |

```
.venv\Scripts\python.exe -m unittest discover -s tests -v
# Ran 57 tests ... OK
```

---

## 11. Recuentos de cada etapa del pipeline

| Etapa | Fuente 643 | Fuente 1044 | Combinado |
|---|---|---|---|
| Entries procesados | 60.554 | 24.245 | — |
| Expedientes distintos (clave expediente+órgano) | 39.374 | 15.416 | 54.790 (deduplicado entre fuentes) |
| Con primera publicación en la ventana 23-25/11 | 952 (357+595) | — | **1.559** |
| Con primera publicación el 24/11 exacto | — | — | **566** (413 de 643, 153 de 1044) |
| → con señal automática de ámbito | — | — | 40 (25 confirmados, 13 descartados, 2 dudosos) |
| → ámbito confirmado tras revisión individual | — | — | 25 |
| → + importe sin IVA < 70.000 € | — | — | 12 |
| → sin lotes reales (≥2) → **licitaciones.csv** | — | — | **11** |
| → con ≥2 lotes → **frontera.csv** | — | — | **1** |
| Ámbito dudoso (sin forzar decisión) → **pendientes.csv** (día exacto) | — | — | 1 |
| Resto del día exacto → **excluidos.csv** | — | — | 553 |
| Contexto 23/25-11 con señal de ámbito → **pendientes.csv** | — | — | 103 |
| Contexto 23/25-11 sin señal → **excluidos.csv** | — | — | 890 |

Total: 1.559 = 11 + 1 + 1.443 + 104.

Tiempo real del pipeline completo (dos fuentes, streaming): **~66 segundos**
por ejecución de `src/pipeline.py` (se ejecutó 4 veces durante el desarrollo:
versión inicial, tras el refactor de testabilidad, y dos veces tras el fix del
bug de colisión).
