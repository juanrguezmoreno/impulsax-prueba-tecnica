"""Revisión manual individual de los candidatos tecnológicos — Fase 2, paso 8.

El enunciado es explícito: "No incluyas automáticamente un expediente por
tener un CPV tecnológico. No excluyas automáticamente un expediente por tener
un CPV poco apropiado." La señal automática de `criterios.motivos_ambito`
(CPV ∪ keyword) solo identifica *candidatos a revisar*; este fichero es la
revisión, expediente por expediente, leyendo título/objeto/lotes.

Alcance de la revisión: TODOS los expedientes cuya primera publicación es
exactamente el 24/11/2026 (`en_dia_objetivo`) y que tienen alguna señal
automática de ámbito (40 candidatos: 25 confirmados, 13 descartados como
falsos positivos, 1 descartado por lotes —Menorca— y 1 dudoso sin decidir;
una entrada más, 2026-02, se añadió por revisión forzada sin señal automática). Para los de la ventana de contexto
(23/25-11, sin ser el día exacto) no se hizo revisión individual uno a uno:
quedan en `pendientes.csv` con la señal automática tal cual, sin
`ambito_confirmado` — es una decisión de alcance explícita (ver
`research/validation.md`), no un descarte silencioso.

Cada entrada documenta el MOTIVO de la decisión, citando qué del título/objeto/
lotes la sostiene. `None` significa "revisado, pero no se puede decidir sin
más información" -> va a pendientes.csv, nunca a licitaciones ni excluidos.

14 de estos 40 candidatos se verificaron ADEMÁS contra su ficha oficial vía
Playwright (fecha de publicación y presupuesto exactos) — ver
`research/evidence/verificacion_oficial_fase2.json`. Uno de ellos reveló un
hallazgo importante: el expediente `PcPG/2026/829652` (Galicia, fuente 1044)
tiene los campos `TaxExclusiveAmount`/`EstimatedOverallContractAmount`
intercambiados respecto al significado habitual (ver motivo del propio
expediente) — se corrige aquí con el importe real tomado de la ficha oficial.
"""

from __future__ import annotations

# clave = (fuente, expediente) EXACTOS como aparecen en candidates.json.
# ambito_confirmado: True | False | None (None = pendiente, no decidido)
REVISION: dict[tuple[str, str], dict[str, object]] = {
    # ---- señal automática, pero importe ya excluye (>=70.000 €) ----------
    ("1044", "002_26000121"): {
        "ambito_confirmado": True,
        "motivo": (
            "Evolución/renovación/mantenimiento de la plataforma multicanal de "
            "atención ciudadana (PMAC) del Ayuntamiento de Barcelona: software "
            "de atención ciudadana. Ámbito confirmado; excluido solo por importe "
            "(4.212.936,81 € >= 70.000 €)."
        ),
    },
    ("1044", "ARC-2027-48"): {
        "ambito_confirmado": True,
        "motivo": (
            "Mantenimiento informático y helpdesk de una plataforma digital "
            "(Simbiosis Industrial de Cataluña). Ámbito confirmado; excluido "
            "solo por importe (125.000 € >= 70.000 €)."
        ),
    },
    ("1044", "EJIE-2026-149"): {
        "ambito_confirmado": True,
        "motivo": (
            "Mantenimiento evolutivo de un sistema de información (Registro "
            "General de Aguas). Ámbito confirmado; excluido solo por importe "
            "(205.811,14 € >= 70.000 €)."
        ),
    },
    ("1044", "EJIE-2026-154"): {
        "ambito_confirmado": True,
        "motivo": (
            "Suscripciones de software (Microsoft). Ámbito confirmado; "
            "excluido solo por importe (133.391,40 € >= 70.000 €)."
        ),
    },
    ("1044", "LA10255"): {
        "ambito_confirmado": False,
        "motivo": (
            "'desenvolupament' se refiere al desarrollo/ejecución del propio "
            "contrato administrativo ('preparació, adjudicació, desenvolupament "
            "... del contracte'), no a desarrollo de software. Es un servicio "
            "analítico de laboratorio municipal de aguas. Falso positivo de "
            "keyword."
        ),
    },
    ("643", "172/2026/148"): {
        "ambito_confirmado": True,
        "motivo": (
            "Renovación de sistema de seguridad perimetral (firewall); CPV "
            "48730000 es software de seguridad. Ámbito confirmado; excluido "
            "solo por importe (87.920,64 € >= 70.000 €)."
        ),
    },
    ("643", "2026-04650"): {
        "ambito_confirmado": True,
        "motivo": (
            "Prueba de concepto de una plataforma de virtualización de tarjetas "
            "sin contacto (RENFE): proyecto de TI. Ámbito confirmado; excluido "
            "solo por importe (235.000 € >= 70.000 €)."
        ),
    },
    ("643", "2026/22706/034"): {
        "ambito_confirmado": True,
        "motivo": (
            "Servicio informático explícito para la gestión del espacio de "
            "datos BIFAP, con lotes de explotación de base de datos y tareas "
            "ETL. Ámbito confirmado; excluido solo por importe (1.302.336 € "
            ">= 70.000 €). Tiene 2 lotes (no afecta: ya excluido por importe)."
        ),
    },
    ("643", "2026_052"): {
        "ambito_confirmado": False,
        "motivo": (
            "Actualización de un sistema BMS (Building Management System: "
            "climatización/control de edificio). Es automatización de "
            "instalaciones, no desarrollo web/software/IA en el sentido del "
            "reto, aunque el CPV 72000000 (división genérica de servicios TI) "
            "coincidiera. Decisión manual: fuera de ámbito."
        ),
    },
    ("643", "26/ANT/61612"): {
        "ambito_confirmado": True,
        "motivo": (
            "Licencia de software científico MathWorks/MATLAB con soporte. "
            "Ámbito confirmado; excluido solo por importe (116.582 € >= "
            "70.000 €)."
        ),
    },
    (
        "643",
        "5100077608 MAD-26-10-29 Serv Soport evalua proveed",
    ): {
        "ambito_confirmado": False,
        "motivo": (
            "'Servicios de Soporte para evaluación de proveedores' (Navantia): "
            "el título no indica desarrollo de software/web/IA; parece un "
            "servicio de gestión/evaluación de proveedores, no informático, a "
            "pesar de la división CPV 72 genérica."
        ),
    },
    ("643", "C51260826003"): {
        "ambito_confirmado": False,
        "motivo": (
            "'Sustitución de sistemas de contención' = barreras de seguridad "
            "en carretera (guardarraíles). La keyword 'aplicación' matcheó en "
            "el sentido de 'aplicación de criterios normativos', no software. "
            "Falso positivo claro."
        ),
    },
    ("643", "P4103400J-2026/000463-PCA"): {
        "ambito_confirmado": True,
        "motivo": (
            "Proyecto de 'territorio inteligente' con lotes de movilidad, "
            "seguridad electrónica y redes/información ciudadana: "
            "digitalización/smart city. Ámbito confirmado; excluido solo por "
            "importe (675.000 € >= 70.000 €). Tiene 5 lotes (no afecta: ya "
            "excluido por importe)."
        ),
    },
    ("643", "PSS/2026/0000104435"): {
        "ambito_confirmado": False,
        "motivo": (
            "'Inteligencia comercial' = inteligencia de mercado/promoción de "
            "inversiones (captación de inversores chinos), no inteligencia "
            "artificial. Falso positivo semántico; CPV 72221000 es consultoría "
            "empresarial, no TI."
        ),
    },
    ("643", "Serv.-2026/006"): {
        "ambito_confirmado": None,
        "motivo": (
            "CPV específico 72413000 (diseño de sitios web) coincide, pero el "
            "título ('gestión de herramientas de comunicación y difusión' de "
            "un centro de innovación social) no confirma explícitamente un "
            "desarrollo web. Confianza media; no se fuerza la decisión. No "
            "cambia el resultado: ya excluido por importe (215.356,85 € >= "
            "70.000 €)."
        ),
    },
    ("643", "TEC0007314"): {
        "ambito_confirmado": False,
        "motivo": (
            "Sistema de seguimiento/monitorización marítima para una reserva "
            "marina (financiado FEMPA): infraestructura de monitorización "
            "medioambiental, no un proyecto de software/web/IA en el sentido "
            "del reto."
        ),
    },
    ("643", "UGR/2026/0114"): {
        "ambito_confirmado": True,
        "motivo": (
            "'Adquisición de un Sistema de Inteligencia Artificial Generativa' "
            "— ámbito explícito e inequívoco. Excluido solo por importe "
            "(5.000.000 € >= 70.000 €)."
        ),
    },
    # ---- señal automática + importe < 70.000 € (los que deciden el resultado) --
    ("1044", "006_26001719"): {
        "ambito_confirmado": True,
        "motivo": (
            "'projectes web, aplicacions i altres serveis digitals ... "
            "solucions tecnològiques en l'àmbit digital' — ámbito explícito. "
            "Verificado en ficha oficial: fecha 24/11/2026 10:02, sin IVA "
            "57.953,80 € (coincide exacto con el XML)."
        ),
        "verificado_oficialmente": True,
    },
    ("1044", "006_26001948"): {
        "ambito_confirmado": False,
        "motivo": (
            "Alquiler de material de infraestructura/iluminación para actos "
            "del Monasterio de Pedralbes. 'desenvolupament' = celebración/"
            "desarrollo de los actos (eventos), no desarrollo de software. "
            "Falso positivo de keyword."
        ),
    },
    ("1044", "2026/CO_SSUM/0046"): {
        "ambito_confirmado": True,
        "motivo": (
            "Renovación de licencias CA-PLEX (plataforma de desarrollo de "
            "aplicaciones de Broadcom/CA Technologies) — software. Verificado "
            "en ficha oficial: fecha 24/11/2026 14:25, sin IVA 44.628,09 € "
            "(coincide exacto)."
        ),
        "verificado_oficialmente": True,
    },
    ("1044", "2611MS04"): {
        "ambito_confirmado": True,
        "motivo": (
            "Renovación de licencias Red Hat Enterprise Linux + JBoss "
            "(middleware de aplicaciones) — software. Verificado en ficha "
            "oficial: fecha 24/11/2026 10:42, sin IVA 22.000,00 € (coincide "
            "exacto)."
        ),
        "verificado_oficialmente": True,
    },
    ("1044", "8004330008-2026-0011604"): {
        "ambito_confirmado": True,
        "motivo": (
            "Suministro de la plataforma GLPI en modalidad SaaS (gestión de "
            "TI) — software explícito. Verificado en ficha oficial: fecha "
            "24/11/2026 13:38, sin IVA 57.600,00 € (coincide exacto)."
        ),
        "verificado_oficialmente": True,
    },
    ("1044", "914787/26"): {
        "ambito_confirmado": True,
        "motivo": (
            "Suscripción de licencias del software BIMcollab (colaboración "
            "BIM) — software explícito. Verificado en ficha oficial: fecha "
            "24/11/2026 12:04, sin IVA 32.793,00 € (coincide exacto)."
        ),
        "verificado_oficialmente": True,
    },
    ("1044", "962/2026"): {
        "ambito_confirmado": False,
        "motivo": (
            "'Mantenimiento de equipos y aplicaciones informáticas' con lotes "
            "de marcas de hardware de red/telefonía (Huawei, Mitel, HPE "
            "Simplivity): es mantenimiento de infraestructura/hardware de red, "
            "no desarrollo de software/web/IA, pese a la mención genérica a "
            "'aplicaciones informáticas'."
        ),
    },
    ("1044", "CONMIX-0310/2026"): {
        "ambito_confirmado": True,
        "motivo": (
            "Sistema de digitalización y clasificación automática de "
            "documentos 'usant IA' + asistente virtual/chatbot web con 'IA "
            "Generativa' — ámbito explícito y fuerte (IA + web). Verificado en "
            "ficha oficial: fecha 24/11/2026 12:30, sin IVA 28.181,76 € "
            "(coincide exacto)."
        ),
        "verificado_oficialmente": True,
    },
    ("1044", "PR-2027-50"): {
        "ambito_confirmado": False,
        "motivo": (
            "Trabajo técnico de anonimización de datos personales en "
            "documentos para publicar en un portal de transparencia YA "
            "EXISTENTE. 'portal' se refiere al portal de destino, no a "
            "desarrollo de un portal/software. Es un servicio de protección "
            "de datos/redacción documental, no de TI."
        ),
    },
    ("1044", "PcPG/2026/829652"): {
        "ambito_confirmado": True,
        "motivo": (
            "Suscripciones de software comercial de dictado/transcripción "
            "Invox (reconocimiento de voz) — software, posiblemente con "
            "componente de IA (reconocimiento de voz). Verificado en ficha "
            "oficial (contratosdegalicia.gal): fecha de difusión 24-11-2026 "
            "13:25."
        ),
        "verificado_oficialmente": True,
        "correccion_importe": {
            "motivo": (
                "HALLAZGO: en el XML de esta fuente (1044, plataforma de "
                "Galicia) el campo TaxExclusiveAmount contiene en realidad el "
                "importe CON IVA (29.040,00 €) y EstimatedOverallContractAmount "
                "contiene el importe SIN IVA (24.000,00 €) -- justo al reves "
                "de lo habitual. Confirmado en la ficha oficial en gallego Y en "
                "castellano: 'Orzamento base de licitacion: 29.040,00 con IVA' "
                "/ 'Valor estimado: 24.000,00 sin IVA'; 24.000 x 1.21 = "
                "29.040,00 exacto. Se corrige aqui con los valores reales; no "
                "cambia el resultado final (ambos estan muy por debajo de "
                "70.000 EUR) pero es una limitacion real de la fuente 1044 que "
                "queda documentada."
            ),
            "importe_sin_iva": 24000.0,
            "importe_con_iva": 29040.0,
            "valor_estimado": 24000.0,
        },
        "documentos_obtenidos_manualmente": {
            "pcap": True,
            "ppt": True,
            "motivo": (
                "El XML de la fuente 1044 no trae LegalDocumentReference ni "
                "TechnicalDocumentReference para este expediente (limitación "
                "de 'CODICE reducido' ya documentada), por lo que el indicador "
                "automático de disponibilidad marcaría 'No' pese a que el PCAP "
                "y el PPT SÍ existen y SÍ se analizaron (descargados con "
                "Playwright desde la plataforma de Galicia, protegida con "
                "reCAPTCHA v3; ver data/processed/pliegos/"
                "1044_PcPG_2026_829652.json)."
            ),
        },
    },
    ("643", "1126.1026R"): {
        "ambito_confirmado": False,
        "motivo": (
            "'Suministro e instalación del sistema de megafonía' = equipo de "
            "sonido/altavoces (hardware de audio), no software/web/IA. El CPV "
            "48952000 (clasificado como 'paquete de software') no refleja el "
            "objeto real, que es una instalación de megafonía."
        ),
    },
    ("643", "115909/2026"): {
        "ambito_confirmado": False,
        "motivo": (
            "'Estudio y seguimiento de fauna invertebrada' es investigación "
            "ecológica/biodiversidad. La división CPV 73 (I+D) es genérica y "
            "cubre cualquier investigación, no solo IA. Claramente fuera de "
            "ámbito."
        ),
    },
    ("643", "2026000129/SERV/HAC"): {
        "ambito_confirmado": True,
        "bucket_forzado": "licitaciones",
        "motivo": (
            "Mantenimiento de software explícito por nombre de producto: "
            "VIDsigner (firma electrónica biométrica) y Evalos 8 (control de "
            "presencia). Verificado en ficha oficial: Anuncio de Licitación "
            "24/11/2026 11:33:23, sin IVA 25.200,00 € (coincide exacto). Tiene "
            "2 lotes (uno por cada aplicación). RESOLUCIÓN FINAL (revisión "
            "post-entrega): se traslada de frontera.csv a licitaciones.csv "
            "porque, a diferencia de otros casos fronterizos por lotes, "
            "AMBOS lotes son mantenimiento de software (CPV 72500000 el "
            "lote 1, CPV 72200000/72267000 el lote 2; ver pliego "
            "643_2026000129_SERV_HAC.json) — no hay ningún lote de hardware "
            "u otro ámbito no tecnológico que justifique mantenerlo "
            "separado para revisión. El importe total (25.200 €, suma "
            "exacta de los dos lotes) sigue siendo < 70.000 €."
        ),
        "verificado_oficialmente": True,
    },
    ("643", "2026CONTRA000112"): {
        "ambito_confirmado": True,
        "motivo": (
            "Adquisición de licencias de software Autodesk (CAD/BIM) con "
            "soporte técnico. Verificado en ficha oficial: Anuncio de "
            "Licitación 24/11/2026 14:08:55, sin IVA 33.600,00 € (coincide "
            "exacto)."
        ),
        "verificado_oficialmente": True,
    },
    ("643", "26/ANT/59252"): {
        "ambito_confirmado": True,
        "motivo": (
            "Licencia de software científico ChemDraw (edición de moléculas "
            "químicas) para docencia universitaria — software especializado, "
            "dentro del ámbito de 'software' del reto. Verificado en ficha "
            "oficial: Anuncio de Licitación 24/11/2026 10:26:02, sin IVA "
            "21.098,00 € (coincide exacto)."
        ),
        "verificado_oficialmente": True,
    },
    ("643", "310/26"): {
        "ambito_confirmado": True,
        "motivo": (
            "Licencias DocuWare (plataforma de gestión documental) y bolsa de "
            "horas técnicas de la plataforma — software. Verificado en ficha "
            "oficial: Anuncio de Licitación 24/11/2026 10:01:02, sin IVA "
            "23.170,00 € (coincide exacto)."
        ),
        "verificado_oficialmente": True,
    },
    ("643", "LIC_000014/2026"): {
        "ambito_confirmado": False,
        "bucket_forzado": "excluidos",
        "motivo": (
            "Contrato mixto de 7 lotes: la mayoría son equipamiento informático "
            "(portátiles, sobremesa, monitores, red) y un lote incluye licencia "
            "de software Autocad LT. El objeto está dominado por hardware; el "
            "componente de software es incidental. RESOLUCIÓN FINAL (revisión "
            "post-entrega, ya no se deja como pendiente indefinido): se "
            "excluye del resultado. Motivo cuantitativo verificado en el "
            "pliego (643_LIC_000014_2026.json): el lote de software (AutoCAD "
            "LT) es 1.500,00 € de 15.185,56 € totales (9,9%); el 90,1% "
            "restante son 6 lotes de hardware/accesorios sin relación con "
            "desarrollo web, software a medida o IA. Un único lote de "
            "licencia de software de dibujo, residual frente al objeto "
            "mayoritariamente de hardware, no basta para considerar el "
            "conjunto del contrato dentro del ámbito pedido. Verificado en "
            "ficha oficial: Anuncio de Licitación 24/11/2026 15:13:09, sin "
            "IVA 15.185,56 € (coincide exacto). Tiene 7 lotes."
        ),
        "verificado_oficialmente": True,
    },
    ("643", "PAS 05 - 2026"): {
        "ambito_confirmado": False,
        "motivo": (
            "Ya verificado en la Fase 1 (research/evidence/verificacion_cruzada.json): "
            "el objeto es 'asistencia tecnica y asesoramiento en la implantacion "
            "de medidas en el ambito de la sostenibilidad urbana' (proyecto "
            "SIRBEC/POCTEP). El CPV division 73 (investigacion) es generico; "
            "no es un proyecto de desarrollo web, software ni IA. Falso "
            "positivo confirmado."
        ),
    },
    ("643", "S-04790-2026"): {
        "ambito_confirmado": False,
        "motivo": (
            "Verificado en ficha oficial: el UNICO CPV declarado es 72411000 "
            "(Proveedor de servicios de Internet). Es una linea de conexion a "
            "Internet para la oficina de RTVE en Londres; el 'Firewall' del "
            "titulo es una caracteristica de seguridad incluida en el "
            "servicio de conectividad, no un proyecto de ciberseguridad o "
            "software independiente. Revision inicial (True) corregida a "
            "False tras ver el CPV oficial, que confirma el servicio es "
            "puramente de telecomunicaciones."
        ),
        "verificado_oficialmente": True,
    },
    # ---- 4 candidatos que surgieron tras corregir el bug de colision de
    # ContractFolderID (ver pipeline._clave_agregacion, descubierto en la
    # busqueda complementaria del paso 10) ----------------------------------
    ("643", "2026-065"): {
        "ambito_confirmado": True,
        "motivo": (
            "Contrato mixto de suministro SAAS de la aplicacion de gestion de "
            "RRHH y nominas A3NNUVA + mantenimiento. Software explicito "
            "(CPV 48450000, 48000000, 48900000: paquetes de software). "
            "Verificado en ficha oficial: Anuncio de Licitacion 24/11/2026 "
            "14:43:52, sin IVA 60.450,00 € (coincide exacto)."
        ),
        "verificado_oficialmente": True,
    },
    ("643", "2025/26"): {
        "ambito_confirmado": True,
        "motivo": (
            "Suministro de una aplicacion informatica para gestion tributaria, "
            "recaudacion e inspeccion de impuestos municipales — software de "
            "gestion explicito. Ambito confirmado; excluido solo por importe "
            "(447.091 € >= 70.000 €)."
        ),
    },
    ("643", "43763/2026"): {
        "ambito_confirmado": True,
        "motivo": (
            "Contratacion de un sistema EDR (Endpoint Detection and Response) "
            "y trazabilidad del dato — software de ciberseguridad explicito. "
            "Ambito confirmado; excluido solo por importe (256.724 € >= "
            "70.000 €)."
        ),
    },
    ("643", "202600000099"): {
        "ambito_confirmado": True,
        "motivo": (
            "'Servicio de gestion y ordenacion documental' con CPV de "
            "servicios de gestion documental TI (72512000, 72310000, "
            "72317000, division 72 de servicios informaticos). Ambito "
            "confirmado con confianza media (el titulo no detalla un sistema "
            "concreto); excluido solo por importe (1.937.180,53 € >= "
            "70.000 €), asi que no afecta al resultado."
        ),
    },
    # ---- hallazgo post-entrega (revision independiente del Excel) --------
    # Sin señal automática (CPV único 79340000 = publicidad; el título usa
    # "entorno digital", no "web"), por lo que decidir_bucket() lo habría
    # excluido sin llegar a esta tabla. forzar_revision=True hace que
    # clasificar.decidir_bucket lo evalúe igualmente (ver ese fichero).
    ("1044", "2026-02"): {
        "ambito_confirmado": True,
        "forzar_revision": True,
        "bucket_forzado": "licitaciones",
        "motivo": (
            "Contrato MIXTO de comunicación + desarrollo web, incluido. "
            "Justificación principal: el apartado 3.7 del PPT ('Desarrollo, "
            "gestión y evolución del entorno web y digital', pág. 7 del PDF) "
            "obliga a la adjudicataria a diseñar e implementar nuevas páginas "
            "y secciones, desarrollar nuevas funcionalidades, mejorar la "
            "arquitectura de información y la experiencia de usuario, SEO, "
            "accesibilidad, seguridad y contenidos multilingües. Es un "
            "componente real del objeto, no incidental: el baremo (apartado "
            "M del Cuadro de Características) puntúa 'Gestión del entorno "
            "web, digital y ecosistema CRM' con un máximo de 6 puntos. "
            "Apoyo adicional: el Cuadro de Características (apartado A.1) "
            "declara 5 CPV, entre ellos 72413000 (diseño de sitios web) y "
            "72421000 (desarrollo de aplicaciones de Internet o intranet); "
            "el XML solo trae el CPV 79340000 (publicidad), por lo que el "
            "cribado automático no generó señal y el expediente se revisó "
            "por la vía forzada. Ese Cuadro no estaba referenciado en el XML "
            "ni en la pestaña 'Objeto Contrato' de la ficha; se localizó en "
            "su pestaña 'Ficheros' (contratacion.euskadi.eus). Límite "
            "declarado: el objeto principal es comunicación institucional y "
            "el desarrollo web no tiene desglose económico propio; es una "
            "decisión de ámbito razonada, no un hecho objetivo. Fecha de "
            "publicación (24/11/2026 12:28) e importe (42.000 € sin IVA) "
            "verificados en la ficha oficial. Detalle en "
            "data/processed/pliegos/1044_2026-02.json."
        ),
        "verificado_oficialmente": True,
    },
}


def clave(dossier: dict) -> tuple[str, str]:
    return (dossier.get("fuente", ""), dossier.get("expediente") or "")
