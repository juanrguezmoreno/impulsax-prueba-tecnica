# Fase 1 — Verificación de las fuentes oficiales

**Objetivo final del proyecto**: localizar las licitaciones publicadas en España el
**24/11/2026** relacionadas con desarrollo web, software e inteligencia artificial
con importe **inferior a 70.000 €**, y extraer 14 campos de sus PCAP y PPT.

**Alcance de esta fase**: comprobar qué fuentes funcionan de verdad, qué contienen y
qué estrategia de extracción es viable. **No** se implementa el sistema ni se
publica un resultado definitivo.

- Fecha de ejecución: **2026-12-01**, de 10:28 a 11:27 UTC.
- Entorno: Windows 11 Pro 26300, Python **3.13.17** en `.venv`, `curl 8.22.0`.
- Toda cifra de este informe sale de un fichero de `research/evidence/`, citado al
  lado. Nada está estimado ni redondeado a conveniencia.

---

## 1. Fuentes verificadas

| # | Fuente | URL | Estado |
|---|---|---|---|
| 1 | Sindicación 643 — licitaciones en perfiles del contratante alojados en PLACSP, sin menores | `.../sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3_202611.zip` | **Operativa** |
| 2 | Sindicación 1044 — plataformas agregadas (autonómicas), sin menores | `.../sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores_202611.zip` | **Operativa** |
| 3 | Feed ATOM vivo 643 | `.../sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom` | **Operativa** (5.321.692 B) |
| 4 | Feed ATOM vivo 1044 | `.../sindicacion_1044/PlataformasAgregadasSinMenores.atom` | **Operativa** (4.109.586 B) |
| 5 | Buscador oficial de licitaciones | `https://contrataciondelsectorpublico.gob.es/wps/portal/licitaciones` | **Operativa**, requiere navegador |
| 6 | Fichas de expediente (PLACSP y plataformas autonómicas) | `deeplink:detalle_licitacion` / URL de la plataforma | **Operativas** |
| 7 | Documentos PCAP y PPT | `GetDocumentByIdServlet` y dominios autonómicos | **Operativas** |
| 8 | Especificación oficial de sindicación | `.../datosabiertos/especificacion-sindicacion.pdf` | **Disponible** (2,3 MB) |
| 9 | ZIP mensual de **diciembre** 2026 (`_202612.zip`) | ambas sindicaciones | **No existe todavía** |

Dominio base de 1 a 4 y 8: `https://contrataciondelsectorpublico.gob.es`.

Patrón de URLs confirmado en la ficha oficial del Ministerio de Hacienda: mensual
`..._AAAAMM.zip`, anual `..._YYYY.zip`, diario `.atom`; actualización **diaria**.

---

## 2. Resultados reales de las comprobaciones

### 2.1 Comportamiento del servidor

Evidencia: `research/evidence/fuente_*_headers.txt`, `fuente_*_fetch.json`.

| Comprobación | Resultado |
|---|---|
| DNS `contrataciondelsectorpublico.gob.es` | `193.148.34.9`, TCP 443 accesible |
| **`HEAD` sobre `/sindicacion/...`** | **Connection reset.** El WAF (cookies `TS01f2d743`, `TS098d4aa3027`) corta los HEAD. Hay que usar `GET`. |
| `GET /sindicacion/` y `/sindicacion/sindicacion_643/` | **403**, sin listado de directorio |
| User-Agent por defecto de curl | Conexión cortada. Es necesario un User-Agent de navegador. |
| `Invoke-WebRequest` (PowerShell) | Falla: «Se ha terminado la conexión: Error inesperado de recepción» |
| `Accept-Ranges` | **Ausente.** Respuesta `Transfer-Encoding: chunked`; una petición con `Range: 0-511` devolvió **200 completo**, no 206. **No hay descarga reanudable.** |
| Velocidad medida | 117.454 B/s (fuente 643) y 128.623 B/s (fuente 1044) |

### 2.2 Descarga y validez de los ZIP

| | **Fuente 643** | **Fuente 1044** |
|---|---|---|
| Código HTTP | `200 OK` | `200 OK` |
| `Content-Type` | `application/zip` | `application/zip` |
| `Last-Modified` | `Tue, 01 Dec 2026 05:00:28 GMT` | `Tue, 01 Dec 2026 05:00:58 GMT` |
| `ETag` | `"b709e72-6618b67adf4bb"` | `"d66074-6618b6984d37f"` |
| Tamaño descargado | **191.929.970 B** (183,0 MiB) | **14.049.396 B** (13,4 MiB) |
| Firma (4 primeros bytes) | `504b0304` = `PK\x03\x04` **válida** | `504b0304` **válida** |
| `zipfile.is_zipfile()` | `True` | `True` |
| `ZipFile.testzip()` (CRC) | `None` → **todos los CRC correctos** | `None` → **todos correctos** |
| Nº de ficheros | **122**, todos `.atom` | **52**, todos `.atom` |
| Tamaño descomprimido | 1.841.551.669 B (ratio 9,59×) | 275.231.225 B (ratio 19,59×) |
| SHA-256 | `37f6ba6f65c2dcba9e04c4d7b9f9f14004473f3469912369c9d6d749cb0a9727` | `e5289439fe3192c7f4dee2f2f17ecbef9493af1938c425b95f7bce9dd2883087` |
| Duración de la descarga | **1.634,9 s** (27 min 15 s) | 109,3 s |

El tamaño descargado coincide exactamente con el que anuncia el `ETag`
(`0xb709e72` = 191.929.970 y `0xd66074` = 14.049.396), así que la descarga es
íntegra y no truncada.

### 2.3 Contenido de los ZIP

Evidencia: `research/evidence/fuente_*_inspect.json`.

| | Fuente 643 | Fuente 1044 |
|---|---|---|
| Entries | **60.554** | **24.245** |
| `at:deleted-entry` (tombstones) | 129 | 1.740 |
| Expedientes distintos con `DOC_CN` | **28.524** | **13.151** |
| Rango de `atom:updated` | 2026-10-30T14:51:02 … 2026-11-30T20:07:41 | 2026-10-30T15:11:30 … 2026-12-01T02:00:04 |
| Días con snapshot generado (noviembre) | 20 | 21 |
| Duración de la inspección | 46,2 s | 8,4 s |

Cada miembro del ZIP es un snapshot cuyo nombre lleva la fecha y hora de
generación: `<feed>_YYYYMMDD_HHMMSS[_n].atom`, con sufijo `_n` para la paginación
del mismo snapshot.

### 2.4 Presencia de anuncios del 24/11/2026

**Sí hay datos del 24/11/2026 en las dos fuentes.** Medido como expedientes cuya
**primera** publicación de anuncio de licitación cae ese día (ver §3.3):

| | 23/11 | **24/11** | 25/11 | Mediana días laborables de noviembre |
|---|---|---|---|---|
| Fuente 643 | 272 | **357** | 323 | **357** |
| Fuente 1044 | 146 | **147** | 136 | **156** |

El 24/11 de la fuente 643 coincide exactamente con la mediana del mes, y el de la
1044 queda al 94 % de su mediana. **No hay pérdida de contenido medible en el día
objetivo**, pese a la incidencia del servicio (§5).

Combinando las dos fuentes y deduplicando: **504 expedientes** con primera
publicación el 24/11/2026. Las dos fuentes resultaron **disjuntas**: 0 duplicados,
coherente con que 1044 recoge entidades que publican en su propia plataforma
autonómica.

### 2.5 Contraste con el buscador oficial

Evidencia: `research/evidence/buscador_oficial.json`,
`buscador_24112026_sin_importe.png`.

| Consulta | Resultado literal |
|---|---|
| Fecha publicación 24-11-2026 … 24-11-2026 | `Página 1 de 146   Total: 2916` |
| Ídem + Importe hasta 70.000 | `Página 1 de 72   Total: 1422` |

**Estas cifras no son comparables con las de §2.4 y no son la cifra objetivo.** El
filtro *Fecha publicación* del buscador recoge **cualquier** publicación en
plataforma de ese día, no solo el anuncio de licitación: entre los resultados
aparecen expedientes ya resueltos con plazo vencido (`CP-2026-59` con presentación
el 20/10/2026, `SCC-22-2026` el 14/10/2026, `1935` el 11/09/2026). El formulario no
ofrece ningún filtro por tipo de anuncio, así que **no es posible aislar `DOC_CN`
desde el buscador**. Sirve como cota superior y para verificar expedientes uno a uno.

### 2.6 Validación cruzada contra la fuente oficial

Evidencia: `research/evidence/verificacion_cruzada.json`.

**Caso A — `1223/2026`, Ayuntamiento de Galdakao (fuente 1044).** El XML trae dos
bloques `DOC_CN`: `2026-11-20` y `2026-11-24`. Su ficha oficial dice «Fecha de la
primera publicación 20/11/2026 12:20» y «Fecha de la última publicación
24/11/2026 14:21». El mínimo de los `DOC_CN` **coincide** con la primera
publicación oficial. Clasificado correctamente como re-publicación, **no** como
licitación del 24/11.

**Caso B — `PAS 05 - 2026`, Eixo Atlántico do Noroeste Peninsular (fuente 643).** La
ficha oficial dice «Publicación en plataforma 24/11/2026 11:42:19 — Anuncio de
Licitación», presupuesto base sin impuestos **60.000,00 €**, valor estimado
**72.600,00 €**, fin de presentación **09/12/2026 23:59**. Los cuatro campos
**coinciden exactamente** con lo extraído del XML.

### 2.7 Accesibilidad de los PCAP y PPT

Evidencia: `research/evidence/documentos_pcap_ppt.json`.

| | Fuente 643 | Fuente 1044 |
|---|---|---|
| Patrón de URI | `contrataciondelestado.es/FileSystem/servlet/GetDocumentByIdServlet?cifrado=…&DocumentIdParam=…` | dominio de la plataforma autonómica (p. ej. `contratos-publicos.comunidad.madrid`) |
| `DocumentHash` | **presente** (`yWngaDIpVpSpbG/xkSUXvcawUFM=`) | **ausente** |
| Prueba de descarga | `200`, `application/pdf`, 423.930 B, 3,64 s | `200`, `application/pdf`, 737.568 B, 0,32 s |
| `Content-Disposition` | `inline;filename=DOC20261008142815PCAP SC 71 2026.pdf` | — |

El `DocumentIdParam` contiene `/` y `+` sin codificar: hay que usar la URI tal cual
viene en el XML, sin re-normalizar.

---

## 3. Estructura XML encontrada

### 3.1 Namespaces

Idénticos en las dos fuentes y en los feeds vivos:

```
(default)      http://www.w3.org/2005/Atom
cbc            urn:dgpe:names:draft:codice:schema:xsd:CommonBasicComponents-2
cac            urn:dgpe:names:draft:codice:schema:xsd:CommonAggregateComponents-2
cac-place-ext  urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonAggregateComponents-2
cbc-place-ext  urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonBasicComponents-2
at             http://purl.org/atompub/tombstones/1.0
ns7            urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2
```

### 3.2 Esqueleto de un entry

```
atom:feed
  atom:link[@rel="self" | "first" | "next"]       <- "next" apunta al snapshot ANTERIOR
  atom:entry
    atom:id, atom:title, atom:updated
    atom:link/@href                               <- enlace directo al expediente
    atom:summary                                  <- "Id licitacion; Organo; Importe; Estado"
    cac-place-ext:ContractFolderStatus
      cbc:ContractFolderID                        <- n.o de expediente
      cbc-place-ext:ContractFolderStatusCode      <- PUB, EV, ADJ, RES, PRE, ANUL
      cac-place-ext:LocatedContractingParty       <- organo + jerarquia ParentLocatedParty
      cac:ProcurementProject                      <- objeto, importes, CPV, duracion, lugar
      cac:TenderingTerms                          <- criterios, prorrogas, lugar de presentacion
      cac:TenderingProcess                        <- procedimiento, fecha limite
      cac:LegalDocumentReference                  <- PCAP
      cac:TechnicalDocumentReference              <- PPT
      cac:AdditionalDocumentReference             <- anexos
      cac:ProcurementProjectLot                   <- lotes
      cac:TenderResult                            <- adjudicacion (si procede)
      cac-place-ext:ValidNoticeInfo  (repetido)   <- publicaciones por tipo de anuncio
  at:deleted-entry                                <- tombstone
```

Muestras completas en `research/samples/` (una con PCAP+PPT, una con lotes y una
con prórroga, por fuente).

### 3.3 La fecha de publicación: dos trampas y la regla correcta

Esto es lo más delicado de toda la fase.

**Trampa 1 — `atom:entry/updated` no es la publicación.** Es la última
actualización. Caso real: un entry con `updated = 2026-11-30T20:07:41` cuyo
expediente se había **adjudicado el 2026-10-21**.

**Trampa 2 — un `IssueDate` cualquiera de `DOC_CN` tampoco lo es.** Un expediente
acumula **un bloque `ValidNoticeInfo` por cada vez que se publica ese tipo de
anuncio**. Verificado sobre el expediente `1223/2026`:

| Snapshot del ZIP | Bloques `DOC_CN` que trae |
|---|---|
| `..._20261121_030041.atom` | `2026-11-20` |
| `..._20261126_030048_2.atom` | `2026-11-20` **y** `2026-11-24` |

La ficha oficial confirma: primera publicación 20/11, última 24/11.

**Regla correcta**: la publicación inicial es
**`min(IssueDate)` sobre todos los bloques `ValidNoticeInfo` con
`NoticeTypeCode = DOC_CN` del expediente, agregando todos los snapshots del mes.**

Ruta completa:

```
cac-place-ext:ValidNoticeInfo
  cbc-place-ext:NoticeTypeCode                     <- DOC_CN
  cac-place-ext:AdditionalPublicationStatus
    cbc-place-ext:PublicationMediaName             <- "Perfil del contratante"
    cac-place-ext:AdditionalPublicationDocumentReference
      cbc:IssueDate                                <- la fecha
```

**Impacto cuantificado.** Para el día objetivo en la fuente 1044, la regla ingenua
(«tiene algún `DOC_CN` con fecha 24/11») da **340** expedientes; la regla correcta
da **147**. Son **193 expedientes de más, un 57 % de sobre-conteo evitado**.

Visto sobre toda la ventana 23–25/11, la clasificación queda así:

| | Fuente 643 | Fuente 1044 |
|---|---|---|
| Expedientes con algún `DOC_CN` en la ventana | 1.370 | 856 |
| → primera publicación = 24/11 | **357** | **147** |
| → primera publicación = 23/11 o 25/11 | 595 | 282 |
| → **re-publicación**: primera publicación anterior a la ventana | **418** | **427** |

Es decir, en la fuente 1044 **la mitad** de los expedientes que exhiben un `DOC_CN`
en la ventana son en realidad re-publicaciones de licitaciones más antiguas.

### 3.4 Tipos de anuncio observados (`NoticeTypeCode`)

Conteo de bloques, no de expedientes.

| Código | Fuente 643 | Fuente 1044 | Significado |
|---|---|---|---|
| `DOC_CN` | 63.976 | 47.242 | **Anuncio de licitación** |
| `DOC_CD` | 50.078 | 0 | Documento complementario |
| `DOC_CAN_ADJ` | 29.798 | 18.760 | Anuncio de adjudicación |
| `DOC_FORM` | 18.784 | 14.432 | Formalización |
| `DOC_PIN` | 3.794 | 392 | Anuncio previo de información |
| `DOC_MOD` | 2.519 | 1.417 | Modificación |
| `DOC_PIN_RTL` | 1.307 | 0 | Anuncio previo, rectificación |
| `DESISTIMIENTO` | 279 | 120 | Desistimiento |
| `DOC_CCN` | 159 | 0 | Corrección del anuncio |
| `RENUNCIA` | 45 | 14 | Renuncia |
| `ANUL_CN` / `ANUL_CAN_ADJ` / `ANUL_FORM` / `ANUL_PIN` | 0 | 31 / 24 / 5 / 3 | Anulaciones |
| `DOC_DESC` / `DOC_ATPV` | 6 / 3 | 0 | Otros |

### 3.5 Estados (`ContractFolderStatusCode`), fuente 643

`RES` 19.170 · `EV` 16.619 · `PUB` 13.993 · `ADJ` 10.362 · `PRE` 335 · `ANUL` 75.

---

## 4. Campos relevantes

Rutas verificadas sobre entries reales, con la cobertura medida en cada fuente.

| Campo pedido | Ruta XML | 643 | 1044 |
|---|---|---|---|
| **Nº de expediente** | `ContractFolderStatus/cbc:ContractFolderID` | 100 % | 99,93 % |
| **Órgano de contratación** | `LocatedContractingParty/cac:Party/cac:PartyName/cbc:Name` (+ `PartyIdentification[@schemeName=DIR3\|NIF\|ID_PLATAFORMA]`, jerarquía en `ParentLocatedParty`) | sí | sí |
| **Título** | `atom:entry/title` | 100 % | 100 % |
| **Enlace directo** | `atom:entry/link/@href` | `deeplink:detalle_licitacion` | URL de la plataforma autonómica |
| **Objeto** | `cac:ProcurementProject/cbc:Name` | 100 % | 100 % |
| — su descripción larga | `cac:ProcurementProject/cbc:Description` | **0 %** | **0 %** |
| **Presupuesto sin IVA** | `cac:BudgetAmount/cbc:TaxExclusiveAmount` | 100 % | 99,87 % |
| **Presupuesto con IVA** | `cac:BudgetAmount/cbc:TotalAmount` | 100 % | **0 %** |
| Valor estimado | `cac:BudgetAmount/cbc:EstimatedOverallContractAmount` | 100 % | 99,60 % |
| CPV | `cac:RequiredCommodityClassification/cbc:ItemClassificationCode` | 99,53 % | 100 % |
| **Duración** | `cac:PlannedPeriod/cbc:DurationMeasure[@unitCode]` (`ANN`/`MON`/`DAY`) | 90,65 % | 85,76 % |
| **Prórrogas** | `cac:ContractExtension` | 33,32 % | **0 %** |
| **Criterios de adjudicación** | `cac:AwardingTerms/cac:AwardingCriteria` | 94,04 % | **0 %** |
| **Puntuación y fórmulas** | `cac:AwardingCriteria/{cbc:WeightNumeric, cbc:Description, cbc:AwardingCriteriaTypeCode, cbc:AwardingCriteriaSubTypeCode}` | 94,04 % parcial | **0 %** |
| **Fecha y hora límite** | `cac:TenderSubmissionDeadlinePeriod/{cbc:EndDate, cbc:EndTime}` | 92,85 % | 90,74 % |
| **Lugar de presentación** | `cac:TenderRecipientParty/cbc:EndpointID` | 82,96 % | **0 %** |
| **Forma de pago** | — | **no está en el XML** | **no está** |
| **Criterio de baja temeraria** | — | **no está en el XML** | **no está** |
| **PCAP** | `cac:LegalDocumentReference/{cbc:ID, cac:Attachment/cac:ExternalReference/cbc:URI, cbc:DocumentHash}` | 89,75 % | 74,20 % |
| **PPT** | `cac:TechnicalDocumentReference/{…}` | 88,87 % | 72,90 % |
| Anexos | `cac:AdditionalDocumentReference` | 52,60 % | **0 %** |
| Lotes | `cac:ProcurementProjectLot` | 20,00 % | 24,33 % |
| Lugar de ejecución | `cac:RealizedLocation/{cbc:CountrySubentity, cbc:CountrySubentityCode}` (NUTS) | sí | sí |

**Semántica de los importes, confirmada por aritmética sobre un registro real**
(expediente `3038056Y`, Ayuntamiento de Xirivella): `TaxExclusiveAmount` = 10.029,15;
`TotalAmount` = 12.135,27; `EstimatedOverallContractAmount` = 10.029,15. Como
10.029,15 × 1,21 = 12.135,27 exacto, **`TotalAmount` es el presupuesto base CON IVA**
y `EstimatedOverallContractAmount` el valor estimado, independiente del anterior.
Cautela: la ficha oficial de PLACSP solo muestra «presupuesto base sin impuestos» y
«valor estimado», nunca el importe con IVA, así que ese dato no es verificable desde
la ficha y conviene confirmarlo en el PCAP.

**Conclusión sobre los 14 campos**: del XML salen directamente 9. Tres
(**forma de pago**, **criterio de baja temeraria** y el detalle de **puntuación y
fórmulas**) **solo existen en el PCAP**. Para los expedientes de la fuente 1044,
además, **prórrogas**, **criterios de adjudicación**, **lugar de presentación** y
**presupuesto con IVA** tampoco están en el XML. La extracción documental no es un
extra: es imprescindible.

---

## 5. Incidencias

1. **Faltan snapshots diarios de días laborables.** Es la huella medible de la
   incidencia del servicio de datos abiertos.

   | Fuente | Días laborables de noviembre **sin** snapshot generado |
   |---|---|
   | 643 | `2026-11-16`, `2026-11-18`, **`2026-11-24`**, **`2026-11-25`** |
   | 1044 | `2026-11-02`, `2026-11-09`, `2026-11-16`, `2026-11-19`, **`2026-11-25`**, `2026-11-30` |

   En la fuente 643 faltan **tanto el 24/11 como el 25/11**: el día objetivo y el día
   en que esas publicaciones se habrían sindicado. **Aun así el contenido del 24/11
   está presente** (§2.4): el siguiente snapshot generado lo recuperó. Es lo que cabe
   esperar si el fallo fue de generación del fichero y no de captura de datos, pero
   obliga a verificar el resultado final contra el buscador y las fichas.

2. **El ZIP mensual de diciembre 2026 no existe.** `_202612.zip` devuelve
   `HTTP/1.1 200 Error` con `text/html` (soft-404) en las dos sindicaciones. Se
   generará el 2027-01-01. Consecuencia: las actualizaciones posteriores al
   2026-11-30T20:07 (fuente 643) o 2026-12-01T02:00 (fuente 1044) solo están en el
   feed ATOM vivo.

3. **El WAF corta las peticiones `HEAD`** y las que llevan el User-Agent por defecto
   de curl. `Invoke-WebRequest` de PowerShell no funciona contra estos endpoints.

4. **No hay descarga reanudable** (sin `Accept-Ranges`, respuesta `chunked`). Si la
   descarga de 183 MiB se corta a mitad, se reinicia desde cero: 27 minutos.

5. **El buscador oficial no permite aislar el anuncio de licitación.** Sus cifras
   mezclan tipos de anuncio (§2.5).

6. **Corrección de una suposición propia**: el desplegable `Fuente` del buscador no
   separa PLACSP de plataformas autonómicas, como supuse al planificar; es la
   **fuente de financiación europea**. No hay forma de filtrar por plataforma de
   origen desde el buscador, aunque sus resultados cubren ambas (se observaron
   UPV/EHU, CSUC, Institut Català d'Oncologia, Salut Catalunya Central).

7. **`cbc:Description` del proyecto está vacío en el 100 % de los entries** de las
   dos fuentes. El «objeto y trabajos requeridos» no se puede componer solo del XML.

8. **El 2026-11-02 de la fuente 1044 y el de la 643 quedan muy por debajo de la
   mediana** (106 publicaciones iniciales en 643 frente a una mediana de 357). Es un
   lunes posterior al festivo del 1 de noviembre, así que la explicación más probable
   es el calendario, no una incidencia. No afecta al día objetivo.

---

## 6. Limitaciones

- **La fuente 1044 trae un CODICE reducido.** Seis campos están ausentes en los
  24.245 entries: `TotalAmount`, `ProcurementProject/Description`,
  `AwardingCriteria`, `ContractExtension`, `TenderRecipientParty` y
  `AdditionalDocumentReference`. Para esos expedientes, la mitad de los 14 campos
  pedidos depende por completo del PCAP/PPT o de la ficha autonómica.
- **No todos los expedientes publican PCAP/PPT en el XML**: falta el PCAP en el
  10,25 % de la fuente 643 y en el 25,80 % de la 1044. Esos expedientes **no se
  descartan**: hay que ir a su ficha oficial.
- **Riesgo residual de la regla del mínimo `DOC_CN`.** Si la publicación inicial
  fuera anterior a noviembre y el último snapshot no arrastrase la historia
  completa, el mínimo saldría alto y se contaría una re-publicación como nueva. Se
  observó que la historia **sí** se acumula, pero por eso el resultado definitivo
  debe verificarse expediente a expediente contra la fuente oficial.
- **Sin verificación de integridad en la fuente 1044**: no publica `DocumentHash`,
  así que solo se puede calcular el SHA-256 del fichero descargado.
- **El servlet documental de PLACSP es lento** (3,64 s por PDF frente a 0,32 s en la
  plataforma autonómica). Hay que limitar la concurrencia y espaciar las peticiones.
- **Los ZIP se regeneran a diario a las 05:00.** Los SHA-256 de §2.2 identifican la
  versión exacta usada; una ejecución futura obtendrá otros ficheros.
- **El buscador es un portlet JSF con estado**: el prefijo de los identificadores de
  campo (`viewns_Z7_…`) depende de la instancia del portlet y puede cambiar entre
  sesiones. Hay que localizar los campos por etiqueta o por `title`, nunca por id
  fijo. Vaciar un campo y reenviar **reinicia** el formulario y pierde los resultados.
- **No se ha comprobado ninguna plataforma autonómica distinta** de las dos que
  aparecieron en las validaciones (Euskadi y Comunidad de Madrid). Si la Fase 2
  necesita consultar otras, habrá que verificar cada una.
- **El 24/11/2026 cae en el pasado reciente**, así que los plazos de presentación de
  muchos expedientes pueden haber vencido ya. No afecta a la extracción, pero sí al
  valor comercial del resultado.

---

## 7. Estrategia recomendada de extracción

**Principio**: cribado amplio primero (maximiza cobertura), resolución estricta
después (maximiza precisión), y motivo registrado en cada paso. Pipeline lineal, un
fichero por etapa, salida auditable en cada una. Sin arquitectura innecesaria.

1. **Fuentes.** Los dos ZIP mensuales `_202611` como fuente primaria. Son disjuntos,
   así que hacen falta los dos. El feed ATOM vivo solo como complemento para
   actualizaciones de diciembre.

2. **Cribado amplio** → `data/processed/candidatos.csv`. Un expediente entra si
   cumple las tres condiciones:
   - `min(DOC_CN IssueDate)` ∈ {23, 24, 25}/11/2026 — ventana, no solo el día;
   - **cualquiera** de los tres importes < 70.000 € **o** importe ausente;
   - CPV en lista blanca (divisiones **48**, **72**, **73**) **∪** keyword en
     título/objeto (`inteligencia artificial`, `IA`, `machine learning`, `web`,
     `software`, `aplicación`, `portal`, `informátic*`, `digitalización`, `API`,
     `ERP`, `CRM`, `chatbot`, `ciberseguridad`, …).

   Ya implementado y reutilizable en `src/criterios.py`.

3. **Deduplicación** por `ContractFolderID` + órgano, conservando la copia de la
   fuente 643 cuando exista en las dos (su CODICE es más completo) y anotando de qué
   fuente vino cada una.

4. **Verificación en fuente oficial de TODOS los candidatos** vía Playwright: ficha
   `deeplink:detalle_licitacion` (643) o URL de la plataforma autonómica (1044).
   Confirma que la publicación inicial es del **24/11/2026** y completa los importes
   ausentes. Obligatoria para los de datos incompletos; **ninguno se descarta sin
   esta comprobación**. Con ~500 candidatos brutos y ~35 en ámbito, el volumen es
   manejable incluso a mano.

5. **Resolución final** en tres listas disjuntas, con el motivo en cada fila:
   - `output/licitaciones.csv` — publicación inicial 24/11/2026 **∧**
     `TaxExclusiveAmount` < 70.000 € **∧** ámbito tecnológico confirmado;
   - `output/frontera.csv` — sin `TaxExclusiveAmount`; o `TaxExclusiveAmount` ≥
     70.000 pero otro importe por debajo; o importe en la franja 65.000–70.000 €; o
     lotes cuya suma supera el umbral; o discrepancia entre ZIP y ficha oficial;
   - `output/excluidos.csv` — con la regla exacta que lo excluyó.

   Un importe ausente es `null`, **nunca 0**.

6. **Descarga documental** a `data/documents/`: PCAP desde
   `LegalDocumentReference`, PPT desde `TechnicalDocumentReference`, usando la URI
   **tal cual** viene en el XML. Verificar `DocumentHash` cuando exista (solo 643) y
   calcular SHA-256 siempre. Concurrencia ≤ 2 y espera entre peticiones.

7. **Extracción de los 14 campos del PDF.** Nueve se pre-rellenan del XML y se
   confirman contra el PDF; **forma de pago**, **criterio de baja temeraria** y el
   detalle de **puntuación y fórmulas** solo pueden salir del PCAP. Cada valor
   extraído guarda su procedencia (fichero, página, offset). Lo no encontrado se
   marca `null` y pasa a una cola de revisión: **nunca se inventa ni se rellena con
   0**. Dependencias a instalar entonces, no antes: `pypdf` o `pdfplumber`.

### Cifra indicativa de volumen (no es el resultado definitivo)

Aplicando los pasos 2–3 y la clasificación de importe de `src/criterios.py` sobre
los expedientes con primera publicación el 24/11/2026, **sin** la verificación
oficial del paso 4. Evidencia: `research/evidence/indicativo_ambito_24112026.csv`.

| | Expedientes |
|---|---|
| Primera publicación `DOC_CN` = 24/11/2026 (643 + 1044, deduplicado) | **504** |
| De ellos, en ámbito tecnológico (CPV ∪ keywords) | **35** (20 de 643, 15 de 1044) |
| Con presupuesto base sin IVA < 70.000 € | **19** |
| Excluidos por importe | 16 |
| De los 19, con PCAP y PPT referenciados en el XML | 18 |

Entre esos 35 hay **falsos positivos de ámbito ya identificados**: `PAS 05 - 2026`
entra por la división CPV 73 pero su objeto es «asistencia técnica y asesoramiento
en sostenibilidad urbana», y en la fuente 1044 apareció un «servicio de análisis
microbiológicos» con CPV tecnológico. Confirma que el paso 4 y la revisión manual del
ámbito son imprescindibles: **la lista final será más corta que 19**.

---

## 8. Tiempo empleado

| Bloque | Duración |
|---|---|
| Investigación previa, sondeo de endpoints y de la estructura XML | ~25 min |
| Scaffolding, `.gitignore`, `src/fetch_sources.py` | ~10 min |
| Descarga de los dos ZIP (desatendida, en background) | 29 min (27:15 + 1:49) |
| `src/inspect_sources.py`, corrección de la regla de publicación y 16 tests | ~35 min |
| Contraste con el buscador y validación cruzada de 2 expedientes | ~15 min |
| Inspección de los dos ZIP | 55 s |
| Redacción de este informe y de la bitácora | ~20 min |
| **Total de reloj** (las descargas se solaparon con el desarrollo) | **~1 h 00 min** (10:28–11:27 UTC) |

---

## 9. Reproducir estas comprobaciones

```powershell
.venv\Scripts\python.exe src\fetch_sources.py                 # descarga + verifica (~29 min)
.venv\Scripts\python.exe src\fetch_sources.py --verify-only   # revalida sin descargar
.venv\Scripts\python.exe src\inspect_sources.py               # inspecciona y genera evidencia
.venv\Scripts\python.exe src\indicativo.py                    # cifra indicativa de §7
.venv\Scripts\python.exe -m unittest discover -s tests -v     # 16 tests, 0 dependencias
```

| Fichero | Qué hace |
|---|---|
| `src/fetch_sources.py` | Descarga los dos ZIP con `curl`, verifica firma, CRC, nº de ficheros y SHA-256, y escribe la evidencia HTTP. |
| `src/inspect_sources.py` | Recorre los ZIP en streaming con `iterparse`, mide cobertura de campos, series de publicación, huecos de generación y clasifica la ventana 23–25/11. |
| `src/criterios.py` | Lista blanca de CPV, keywords y clasificación de importe en incluido / frontera / excluido, con motivo. |
| `src/indicativo.py` | Combina las dos fuentes y aplica los criterios para dar el orden de magnitud de §7. |
| `tests/test_inspect.py` | 16 tests sobre importes ausentes, la regla de publicación inicial, la deduplicación y la detección de huecos. |

La Fase 1 **no ha instalado ninguna dependencia**: `pip list` sigue mostrando solo
`pip`. Todo se resuelve con la biblioteca estándar y el `curl` del sistema.
