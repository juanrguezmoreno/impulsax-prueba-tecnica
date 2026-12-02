# Guion del vídeo explicativo (2-4 minutos)

Para grabar con captura de pantalla sobre el repositorio y el Excel final.
Tiempos orientativos: la suma de los bloques 0-6 es 3 min 30 s; sin el
bloque 4 (recortable) quedan 2 min 55 s. Para llegar a 2 min, además,
fusionar los bloques 1 y 2.

---

## 0. Plano de apertura (10 s)

*(Pantalla: README.md del repositorio)*

> "Esto es el resultado del reto de Impulsax: las licitaciones publicadas el
> 24 de noviembre de 2026 en España sobre desarrollo web, software e
> inteligencia artificial, por debajo de 70.000 euros. Son 13 confirmadas,
> con los pliegos ya leídos y los cuatro bloques extraídos. Os explico cómo
> se llegó a esa cifra y por qué me fío de ella."

## 1. Las fuentes y el primer obstáculo (30 s)

*(Pantalla: research/sources.md, tabla de verificación de los ZIP)*

> "Los datos vienen de las dos sindicaciones oficiales de la Plataforma de
> Contratación: perfiles del contratante y plataformas autonómicas
> agregadas. Son ZIP de Atom/XML que se regeneran cada noche. El primer
> problema no es técnico, es de datos: la fecha que uno esperaría usar,
> `updated`, no es la fecha de publicación. Verifiqué un caso real donde
> `updated` marcaba el 30 de noviembre para un expediente que en realidad se
> había adjudicado en octubre."

## 2. La trampa de la fecha de publicación (35 s)

*(Pantalla: CLAUDE.md, sección "Decisión crítica")*

> "La fecha de publicación real está en un bloque que se llama
> `ValidNoticeInfo`, con un código `DOC_CN` para el anuncio de licitación.
> Pero tiene una segunda trampa: un expediente puede tener varios `DOC_CN` si
> se republica. Encontré un caso real, un ayuntamiento vasco, con un `DOC_CN`
> el día 20 y otro el día 24 del mismo expediente. Su ficha oficial decía
> literalmente 'primera publicación: 20 de noviembre'. La regla correcta es
> el mínimo de todos los `DOC_CN`, agregando el historial completo del mes,
> no uno cualquiera."

## 3. El bug que encontró la propia verificación (40 s)

*(Pantalla: research/validation.md §3.2, o el diff del commit)*

> "Esto es lo más interesante de todo el proceso. Hice una búsqueda
> complementaria en el buscador oficial, filtrando por un código CPV de
> software, para comprobar que no se me escapaba ninguna licitación. Y
> apareció una, de un organismo de Mallorca, con fecha de publicación
> correcta, que no estaba en mi resultado. Investigando por qué, encontré
> que el número de expediente no es único: dos organismos distintos —uno en
> Mallorca y otro en Algeciras— usaban el mismo código, '2026-065'. Mi
> agregación los estaba fusionando por error y el expediente de Mallorca
> desaparecía en silencio. Lo corregí usando expediente más órgano como
> clave, y recuperé 178 expedientes que estaban ocultos por ese mismo bug."

## 4. El filtrado y por qué no basta con el CPV (35 s) — recortable

*(Pantalla: Excel, hoja 5 "Descartados revisados")*

> "Para el filtro de ámbito usé una lista de códigos CPV más palabras clave
> en castellano, catalán, gallego y euskera. Pero el enunciado es explícito:
> un CPV tecnológico no vale para incluir automáticamente. Revisé a mano los
> 40 candidatos con alguna señal, leyendo título y pliego de cada uno. Trece
> eran falsos positivos: por ejemplo, un expediente etiquetado como
> 'inteligencia comercial' no tenía nada que ver con inteligencia artificial,
> era promoción de inversiones."

## 5. Los pliegos: los cuatro bloques (35 s)

*(Pantalla: Excel, hoja 2 "Licitaciones", columnas de los 4 bloques)*

> "Para cada una de las trece licitaciones descargué el PCAP y el PPT,
> verificando el hash cuando la fuente lo publicaba, y extraje los cuatro
> bloques que pedía el reto: qué piden, cuánto pagan, el baremo completo con
> la fórmula del precio y el criterio de baja temeraria, y el cierre. Cada
> dato tiene su cita: documento y página exactos, para que se pueda
> comprobar sin confiar en mi palabra."

## 6. Límites y cierre (25 s)

*(Pantalla: Excel, hoja 7 "Cobertura y límites")*

> "No afirmo que esto sea exhaustivo. El buscador oficial me bloqueó cuando
> intenté ampliar la búsqueda complementaria a más códigos CPV, y lo digo
> explícitamente en el informe en vez de ocultarlo. Las limitaciones reales
> —qué se comprobó y qué no— están documentadas en la última hoja del Excel
> y en `research/validation.md`. El código, las 57 pruebas automáticas y
> toda la evidencia están en el repositorio para quien quiera auditarlo."

---

## Notas de grabación

- Herramientas a mostrar en pantalla: VS Code o terminal con el repositorio
  abierto, y el Excel final abierto en una segunda ventana.
- No hace falta grabar la cara; con voz en off sobre las capturas basta.
- Si se recorta a 2 minutos: fusionar bloques 1+2 en uno solo (fuentes +
  trampa de la fecha) y quitar el bloque 4.
- Para acercarse a 4 minutos (ya se está en 3:30): añadir una captura rápida de
  `tests/test_pipeline.py` corriendo en verde, para mostrar que la regla de
  la fecha y la deduplicación están cubiertas por tests, no solo por
  explicación.
