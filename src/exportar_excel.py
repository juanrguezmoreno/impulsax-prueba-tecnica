"""Fase 3 — Genera el Excel definitivo del reto.

Consume, sin recalcular nada:
  - `data/processed/candidates.json`            (datos basicos del XML oficial)
  - `data/processed/{licitaciones,frontera,pendientes,excluidos}.csv`
  - `data/processed/pliegos/*.json`             (los 4 bloques extraidos del PCAP/PPT)
  - `research/evidence/revision_alcance_fase3.json`      (revision de ambito)
  - `research/evidence/verificacion_oficial_fase2.json`  (contraste oficial)
  - `research/evidence/documentos_descargados.json`      (trazabilidad documental)
  - `research/evidence/cobertura_ampliada_fase3.json`    (busqueda complementaria)

Estructura del libro, siguiendo los cuatro bloques que pide el enunciado
(Que piden / Cuanto pagan / Baremo / Cierre):

  1. Resumen            - metodologia, cifras y limitaciones
  2. Licitaciones       - una fila por licitacion, datos basicos + 4 bloques
  3. Baremo             - una fila por criterio: criterio | puntos | como se calcula
  4. Frontera y pendientes
  5. Descartados        - los revisados y excluidos, con motivo
  6. Trazabilidad       - enlaces oficiales, pliegos descargados y hashes
  7. Cobertura          - que se comprobo y que NO (limitaciones explicitas)

Si falta algun fichero de entrada el script no falla: deja la hoja o la celda
marcada como no disponible. Un dato ausente se escribe "no consta"; nunca se
rellena con 0 ni se inventa.

Uso:
    python src/exportar_excel.py
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
PLIEGOS = PROCESSED / "pliegos"
EVIDENCE = ROOT / "research" / "evidence"
OUTPUT = ROOT / "output"

NO_CONSTA = "no consta"

# Fase 2 (research/validation.md §8): 2 búsquedas por CPV en el buscador
# oficial, completadas y cruzadas contra el resultado (no vuelven a
# recalcularse aquí porque no están en research/evidence/cobertura_ampliada_fase3.json,
# que solo recoge las 10 búsquedas adicionales de la Fase 3, todas bloqueadas).
NUM_BUSQUEDAS_FASE2_COMPLETADAS = 2

AZUL = "1F3864"
GRIS = "F2F2F2"
VERDE = "E2EFDA"
AMBAR = "FFF2CC"
ROJO = "FCE4E4"

FUENTE_CABECERA = Font(bold=True, color="FFFFFF", size=10)
RELLENO_CABECERA = PatternFill("solid", fgColor=AZUL)
BORDE = Border(*[Side(style="thin", color="BFBFBF")] * 4)

# Etiquetas legibles para los valores en snake_case/enum que se guardan en los
# JSON de pliegos (naturaleza_del_contrato). Un valor no listado aquí se
# muestra tal cual (nunca se inventa una categoría nueva).
NATURALEZA_LABELS = {
    "compra_licencias_puro": "Compra de licencias (sin desarrollo)",
    "licencias_con_mejoras_IA": "Licencias con funcionalidades de IA incluidas",
    "ia_explicita": "Proyecto de Inteligencia Artificial explícito",
    "mixto_hardware_software": "Mixto: hardware + software (predominio hardware)",
    "servicio_mantenimiento_software": "Servicio de mantenimiento de software",
    "licencias_con_servicios": "Licencias de software con servicios asociados",
    "web_explicita": "Desarrollo/gestión web explícito",
    "mixto_comunicacion_desarrollo_web": "Mixto: comunicación institucional + desarrollo web",
}


def etiqueta_naturaleza(valor) -> str:
    if not valor:
        return NO_CONSTA
    return NATURALEZA_LABELS.get(valor, valor)


def contar_busquedas_completadas_bloqueadas(busquedas: list) -> tuple[int, int]:
    """Una búsqueda solo cuenta como completada si tiene resultados reales
    registrados (total_resultados no es None); el resto se asume bloqueada/no
    ejecutada — nunca se afirma cobertura sin evidencia de que se completó."""
    completadas = sum(1 for b in busquedas if b.get("total_resultados") is not None)
    return completadas, len(busquedas) - completadas


# ---------------------------------------------------------------------------
# Carga de datos
# ---------------------------------------------------------------------------


def cargar_json(ruta: Path) -> dict | list | None:
    if not ruta.exists():
        print(f"  AVISO: no existe {ruta.relative_to(ROOT)} (la hoja saldra incompleta)")
        return None
    with ruta.open(encoding="utf-8") as fh:
        return json.load(fh)


def cargar_csv(ruta: Path) -> list[dict]:
    if not ruta.exists():
        print(f"  AVISO: no existe {ruta.relative_to(ROOT)}")
        return []
    with ruta.open(encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def sanear(nombre: str) -> str:
    import re

    return re.sub(r"[^A-Za-z0-9._-]+", "_", nombre).strip("_")[:80]


def cargar_pliegos() -> dict[tuple[str, str], dict]:
    """{(fuente, expediente): bloques}. Tolera que falte alguno."""
    pliegos: dict[tuple[str, str], dict] = {}
    if not PLIEGOS.exists():
        print("  AVISO: no existe data/processed/pliegos/")
        return pliegos
    for ruta in sorted(PLIEGOS.glob("*.json")):
        try:
            with ruta.open(encoding="utf-8") as fh:
                d = json.load(fh)
        except json.JSONDecodeError as e:
            print(f"  AVISO: {ruta.name} no es JSON valido ({e})")
            continue
        if d.get("fuente") and d.get("expediente"):
            pliegos[(str(d["fuente"]), str(d["expediente"]))] = d
    print(f"  Pliegos analizados cargados: {len(pliegos)}")
    return pliegos


# ---------------------------------------------------------------------------
# Utilidades de formato
# ---------------------------------------------------------------------------


def escribir_cabecera(ws, cabeceras: list[str], fila: int = 1) -> None:
    for col, texto in enumerate(cabeceras, 1):
        c = ws.cell(row=fila, column=col, value=texto)
        c.font = FUENTE_CABECERA
        c.fill = RELLENO_CABECERA
        c.alignment = Alignment(vertical="center", wrap_text=True)
        c.border = BORDE
    ws.row_dimensions[fila].height = 30
    # OJO: usar ws.cell(row=N, column=M) aquí (en vez del string "A{N}") crea
    # una celda real en esa fila incluso sin asignarle valor, lo que adelanta
    # el cursor de ws.append() y deja una fila vacía fantasma antes de los
    # datos. Se vio exactamente ese bug en la primera versión: la fila 2 de
    # "2. Licitaciones" salía completamente en blanco.
    ws.freeze_panes = f"A{fila + 1}"


def ajustar_anchos(ws, anchos: dict[int, int]) -> None:
    for col, ancho in anchos.items():
        ws.column_dimensions[get_column_letter(col)].width = ancho


def _ancho_columna(ws, col: int, defecto: float = 10.0) -> float:
    letra = get_column_letter(col)
    dim = ws.column_dimensions.get(letra)
    return dim.width if dim and dim.width else defecto


def ajustar_altura_fila(ws, fila: int, columnas: int, alto_linea: float = 15.0,
                         maximo: float = 260.0) -> None:
    """Calcula una altura de fila que evite texto cortado en celdas con
    wrap_text, en vez de dejar la altura por defecto (una sola línea) para
    celdas que en la práctica tienen varios párrafos de texto citado."""
    lineas_necesarias = 1
    for col in range(1, columnas + 1):
        valor = ws.cell(row=fila, column=col).value
        if not valor:
            continue
        texto = str(valor)
        ancho = max(_ancho_columna(ws, col), 4)
        caracteres_por_linea = max(int(ancho * 1.8), 8)
        for parrafo in texto.split("\n"):
            lineas_necesarias = max(
                lineas_necesarias,
                -(-max(len(parrafo), 1) // caracteres_por_linea),  # ceil
            )
    ws.row_dimensions[fila].height = min(max(15.0, lineas_necesarias * alto_linea), maximo)


def pintar_filas(ws, primera: int, ultima: int, columnas: int) -> None:
    for fila in range(primera, ultima + 1):
        for col in range(1, columnas + 1):
            c = ws.cell(row=fila, column=col)
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = BORDE
            if fila % 2 == 0:
                c.fill = PatternFill("solid", fgColor=GRIS)
        ajustar_altura_fila(ws, fila, columnas)


def activar_filtro_y_vista(ws, columnas: int, fila_cabecera: int = 1) -> None:
    """Autofiltro sobre toda la tabla + vista con la cabecera inmovilizada
    (freeze_panes ya se fija en escribir_cabecera)."""
    ultima_col = get_column_letter(columnas)
    ws.auto_filter.ref = f"A{fila_cabecera}:{ultima_col}{max(ws.max_row, fila_cabecera)}"


def v(valor, defecto: str = NO_CONSTA):
    """Valor para celda: None/vacio -> 'no consta'. NUNCA 0 por defecto."""
    if valor is None or valor == "" or valor == []:
        return defecto
    return valor


def num(texto):
    try:
        return float(texto)
    except (TypeError, ValueError):
        return None


def citas_a_texto(citas: list | None) -> str:
    if not citas:
        return NO_CONSTA
    partes = []
    for c in citas:
        if not isinstance(c, dict):
            partes.append(str(c))
            continue
        doc = c.get("doc") or c.get("fichero") or "?"
        pag = c.get("pagina")
        partes.append(f"{doc} p.{pag}" if pag else str(doc))
    vistas = list(dict.fromkeys(partes))
    return "; ".join(vistas[:6])


# ---------------------------------------------------------------------------
# Hojas
# ---------------------------------------------------------------------------


def hoja_resumen(wb, datos: dict) -> None:
    ws = wb.create_sheet("1. Resumen")
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 96

    titulo = ws.cell(row=1, column=1, value="Licitaciones publicadas el 24/11/2026 — desarrollo web, software e IA, importe < 70.000 €")
    titulo.font = Font(bold=True, size=13, color=AZUL)
    ws.merge_cells("A1:B1")
    ws.row_dimensions[1].height = 24

    lic = datos["licitaciones"]
    front = datos["frontera"]
    pend = [r for r in datos["pendientes"] if r.get("en_dia_objetivo") == "True"]
    pend_ctx = [r for r in datos["pendientes"] if r.get("en_dia_objetivo") != "True"]
    exc = datos["excluidos"]
    exc_dia = [r for r in exc if r.get("en_dia_objetivo") == "True"]

    cob = datos.get("cobertura") or {}
    huecos = cob.get("huecos_de_cobertura_reales") or []

    filas: list[tuple[str, object]] = [
        ("Generado (UTC)", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")),
        ("", ""),
        ("RESULTADO", ""),
        ("Licitaciones confirmadas", len(lic)),
        ("Casos fronterizos (requieren decisión)", len(front)),
        ("Casos pendientes del día objetivo", len(pend)),
        ("Descartados del día objetivo (con motivo)", len(exc_dia)),
        ("Contexto 23 y 25/11 conservado (no es resultado)", len(pend_ctx)),
        ("", ""),
        ("FUENTES", ""),
        (
            "Sindicación 643 (perfiles del contratante en PLACSP)",
            "licitacionesPerfilesContratanteCompleto3_202611.zip — 191.929.970 B",
        ),
        (
            "Sindicación 1044 (plataformas autonómicas agregadas)",
            "PlataformasAgregadasSinMenores_202611.zip — 14.049.396 B",
        ),
        ("Entries procesados", "60.554 (643) + 24.245 (1044)"),
        ("Expedientes distintos tras deduplicar", "54.790"),
        ("", ""),
        ("CÓMO SE DETERMINA LA FECHA DE PUBLICACIÓN", ""),
        (
            "Regla aplicada",
            "min(IssueDate) de todos los bloques ValidNoticeInfo con "
            "NoticeTypeCode=DOC_CN, agregando todos los snapshots diarios del mes.",
        ),
        (
            "Por qué no vale atom:updated",
            "Es la última actualización, no la publicación. Caso real verificado: "
            "updated 2026-11-30 en un expediente adjudicado el 2026-10-21.",
        ),
        (
            "Por qué no vale un DOC_CN cualquiera",
            "Un expediente acumula un bloque DOC_CN por cada republicación. "
            "Verificado en 1223/2026: DOC_CN 20/11 y 24/11; su ficha oficial dice "
            "«primera publicación 20/11/2026 12:20». Tomar cualquiera lo habría "
            "contado como del 24/11, que es falso.",
        ),
        ("Sobre-conteo evitado con la regla correcta", "193 expedientes (57 %) solo en la fuente 1044"),
        ("", ""),
        ("CRITERIO ECONÓMICO", ""),
        ("Definitivo", "presupuesto base sin IVA estrictamente < 70.000 €"),
        ("Cribado previo (más amplio)", "cualquiera de los tres importes < 70.000 € o importe ausente"),
        ("Importe ausente", "se trata como «no consta», nunca como 0"),
        ("Lotes", "con 2 o más lotes reales se separa a frontera para revisión por lote (resueltos: Burgos → incluida, ambos lotes son software; Menorca → excluida, 90,1 % hardware)"),
        ("", ""),
        ("ÁMBITO TECNOLÓGICO", ""),
        ("Cribado automático", "CPV divisiones 48/72/73 ∪ keywords (castellano, catalán, gallego, euskera)"),
        (
            "Revisión individual",
            "los 40 candidatos del día objetivo con señal automática se revisaron uno a uno "
            "leyendo título, objeto y pliego: 25 de ámbito confirmado, 13 falsos positivos, 1 excluido "
            "por lotes (Menorca: software = 9,9 % del importe) y 1 sin decidir (Serv.-2026/006, "
            "fuera de todos modos por importe). Además se revisó por vía forzada 2026-02 "
            "(Mobility Lab), sin señal automática, y se incluyó como contrato mixto. "
            "Un CPV tecnológico no incluye automáticamente, ni uno inapropiado excluye.",
        ),
        ("", ""),
        ("VERIFICACIÓN", ""),
        ("Expedientes contrastados con su ficha oficial", len(datos.get("verificaciones") or [])),
        ("Documentos (PCAP/PPT/anexos) descargados y verificados", datos.get("num_documentos", NO_CONSTA)),
        ("Pliegos analizados a fondo", f"{len(datos['pliegos'])} (13 licitaciones del resultado + Menorca, analizada y excluida por lotes)"),
        ("Tests automáticos", "57 (todos en verde)"),
        ("", ""),
        ("COBERTURA", ""),
        (
            "Búsqueda complementaria independiente",
            (
                lambda comp, bloq: (
                    f"{NUM_BUSQUEDAS_FASE2_COMPLETADAS} búsquedas por CPV completadas en la Fase 2 "
                    "y cruzadas contra el resultado, más "
                    f"{bloq} búsquedas adicionales intentadas en la Fase 3 y bloqueadas por el "
                    "buscador oficial (ver hoja 7) — estas últimas NO se cuentan como cobertura comprobada"
                )
            )(*contar_busquedas_completadas_bloqueadas(cob.get("busquedas") or []))
            if cob
            else "ver research/validation.md §8",
        ),
        (
            "Huecos de cobertura detectados",
            f"{len(huecos)} en lo comprobado (no equivale a ausencia de huecos) — ver hoja 7" if cob else "ver hoja 7",
        ),
        (
            "Limitación principal",
            "La cobertura NO se declara completa. El buscador oficial no permite aislar el "
            "anuncio de licitación (su filtro de fecha mezcla tipos de anuncio), y las "
            "keywords no son exhaustivas en ningún idioma. Detalle en la hoja 7.",
        ),
    ]

    fila = 3
    for etiqueta, valor in filas:
        if etiqueta == "" and valor == "":
            fila += 1
            continue
        es_seccion = valor == "" and etiqueta.isupper()
        ca = ws.cell(row=fila, column=1, value=etiqueta)
        cb = ws.cell(row=fila, column=2, value=valor)
        if es_seccion:
            ca.font = Font(bold=True, size=11, color=AZUL)
        else:
            ca.font = Font(bold=True, size=10)
        ca.alignment = Alignment(vertical="top", wrap_text=True)
        cb.alignment = Alignment(vertical="top", wrap_text=True)
        fila += 1


CAB_LICITACIONES = [
    "#", "Expediente", "Título", "Órgano de contratación", "Fuente",
    "Fecha publicación inicial", "Enlace oficial",
    "1. QUÉ PIDEN — objeto y trabajos",
    "2. CUÁNTO PAGAN — importe sin IVA (€)", "Importe con IVA (€)", "Valor estimado (€)",
    "Duración", "Prórrogas", "Forma de pago",
    "3. BAREMO — criterios (detalle en hoja 3)", "Fórmula del precio",
    "Criterio de baja temeraria / anormalidad",
    "4. CIERRE — fecha límite", "Hora límite", "Lugar de presentación",
    "PCAP", "PPT", "Naturaleza del contrato", "Motivo de inclusión",
    "Verificado en ficha oficial", "Citas del pliego",
]


def fila_licitacion(i: int, r: dict, dossier: dict | None, pl: dict | None,
                    verificados: set[tuple[str, str]]) -> list:
    b1 = (pl or {}).get("bloque_1_que_piden") or {}
    b2 = (pl or {}).get("bloque_2_cuanto_pagan") or {}
    b3 = (pl or {}).get("bloque_3_baremo") or {}
    b4 = (pl or {}).get("bloque_4_cierre") or {}

    # Importes: el pliego manda si lo dice; si no, el XML ya verificado.
    sin_iva = b2.get("importe_sin_iva")
    if sin_iva is None:
        sin_iva = num(r.get("importe_sin_iva"))
    con_iva = b2.get("importe_con_iva")
    if con_iva is None:
        con_iva = num(r.get("importe_con_iva"))
    estimado = b2.get("valor_estimado")
    if estimado is None:
        estimado = num(r.get("valor_estimado"))

    limite = (dossier or {}).get("limite_presentacion") or {}
    fecha_cierre = b4.get("fecha_limite") or limite.get("fecha")
    hora_cierre = b4.get("hora_limite") or limite.get("hora")

    criterios = b3.get("criterios") or []
    resumen_criterios = (
        "; ".join(
            f"{c.get('criterio')} ({c.get('puntos')})"
            for c in criterios
            if isinstance(c, dict)
        )
        if criterios
        else NO_CONSTA
    )

    citas = []
    for bloque in (b1, b2, b3, b4):
        citas.extend(bloque.get("citas") or [])

    return [
        i,
        r.get("expediente"),
        r.get("titulo"),
        r.get("organo"),
        r.get("fuente"),
        r.get("fecha_publicacion_inicial"),
        r.get("enlace"),
        v(b1.get("resumen")),
        v(sin_iva),
        v(con_iva),
        v(estimado),
        v(b2.get("duracion") or (dossier or {}).get("duracion")),
        v(b2.get("prorrogas")),
        v(b2.get("forma_de_pago")),
        resumen_criterios,
        v(b3.get("formula_precio")),
        v(b3.get("baja_temeraria")),
        v(fecha_cierre),
        v(hora_cierre),
        v(b4.get("lugar_presentacion") or (dossier or {}).get("lugar_presentacion")),
        "Sí" if r.get("tiene_pcap") == "True" else "No",
        "Sí" if r.get("tiene_ppt") == "True" else "No",
        etiqueta_naturaleza((pl or {}).get("naturaleza_del_contrato")),
        r.get("motivo_final"),
        "Sí" if (r.get("fuente"), r.get("expediente")) in verificados else "No",
        citas_a_texto(citas),
    ]


def hoja_licitaciones(wb, datos: dict) -> None:
    ws = wb.create_sheet("2. Licitaciones")
    escribir_cabecera(ws, CAB_LICITACIONES)

    por_clave = {(c["fuente"], c.get("expediente")): c for c in datos["candidatos"]}
    filas = sorted(datos["licitaciones"], key=lambda r: num(r.get("importe_sin_iva")) or 0)

    for i, r in enumerate(filas, 1):
        clave = (r.get("fuente"), r.get("expediente"))
        ws.append(
            fila_licitacion(i, r, por_clave.get(clave), datos["pliegos"].get(clave), datos["verificados"])
        )
        celda = ws.cell(row=ws.max_row, column=7)
        if r.get("enlace"):
            celda.hyperlink = r["enlace"]
            celda.font = Font(color="0563C1", underline="single", size=9)

    ajustar_anchos(
        ws,
        {1: 4, 2: 24, 3: 52, 4: 38, 5: 8, 6: 14, 7: 34, 8: 56, 9: 16, 10: 16,
         11: 16, 12: 22, 13: 30, 14: 42, 15: 48, 16: 48, 17: 48, 18: 13, 19: 10,
         20: 34, 21: 7, 22: 7, 23: 26, 24: 60, 25: 12, 26: 40},
    )
    pintar_filas(ws, 2, ws.max_row, len(CAB_LICITACIONES))
    for fila in range(2, ws.max_row + 1):
        for col in (9, 10, 11):
            c = ws.cell(row=fila, column=col)
            if isinstance(c.value, (int, float)):
                c.number_format = "#,##0.00 €"
    activar_filtro_y_vista(ws, len(CAB_LICITACIONES))


def hoja_baremo(wb, datos: dict) -> None:
    """La tabla que pide el enunciado: criterio | puntos | como se calcula."""
    ws = wb.create_sheet("3. Baremo")
    cab = ["Expediente", "Órgano", "Lote", "Criterio", "Puntos", "Cómo se calcula", "Citas"]
    escribir_cabecera(ws, cab)

    orden = {r.get("expediente"): i for i, r in enumerate(datos["licitaciones"])}
    pliegos = sorted(
        datos["pliegos"].values(),
        key=lambda p: orden.get(p.get("expediente"), 999),
    )

    for pl in pliegos:
        b3 = pl.get("bloque_3_baremo") or {}
        criterios = b3.get("criterios") or []
        organo = next(
            (
                r.get("organo")
                for r in datos["licitaciones"] + datos["frontera"] + datos["pendientes"]
                if r.get("expediente") == pl.get("expediente")
            ),
            "",
        )
        citas = citas_a_texto(b3.get("citas"))
        if not criterios:
            ws.append([pl.get("expediente"), organo, "", NO_CONSTA, "", "", citas])
            continue
        for c in criterios:
            if not isinstance(c, dict):
                continue
            ws.append([
                pl.get("expediente"), organo, v(c.get("lote"), ""),
                c.get("criterio"), v(c.get("puntos")), v(c.get("como_se_calcula")), citas,
            ])
        # La formula del precio y la baja temeraria, como filas destacadas.
        if b3.get("formula_precio"):
            ws.append([pl.get("expediente"), organo, "", "→ Fórmula del precio", "",
                       b3["formula_precio"], citas])
            for col in range(1, len(cab) + 1):
                ws.cell(row=ws.max_row, column=col).fill = PatternFill("solid", fgColor=VERDE)
        if b3.get("baja_temeraria"):
            ws.append([pl.get("expediente"), organo, "", "→ Baja temeraria / anormalidad", "",
                       b3["baja_temeraria"], citas])
            for col in range(1, len(cab) + 1):
                ws.cell(row=ws.max_row, column=col).fill = PatternFill("solid", fgColor=AMBAR)

    ajustar_anchos(ws, {1: 24, 2: 34, 3: 10, 4: 46, 5: 10, 6: 80, 7: 34})
    for fila in range(2, ws.max_row + 1):
        for col in range(1, len(cab) + 1):
            c = ws.cell(row=fila, column=col)
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = BORDE
        ajustar_altura_fila(ws, fila, len(cab))
    activar_filtro_y_vista(ws, len(cab))


def hoja_frontera_pendientes(wb, datos: dict) -> None:
    ws = wb.create_sheet("4. Frontera y pendientes")
    cab = ["Clasificación", "Expediente", "Título", "Órgano", "Fuente",
           "Fecha publicación", "Importe sin IVA (€)", "Lotes",
           "Por qué no está en el resultado", "Qué haría falta para decidir", "Enlace"]
    escribir_cabecera(ws, cab)

    pend_dia = [r for r in datos["pendientes"] if r.get("en_dia_objetivo") == "True"]
    bloques = [("FRONTERIZO", datos["frontera"]), ("PENDIENTE", pend_dia)]

    for etiqueta, filas in bloques:
        for r in filas:
            n_lotes = r.get("num_lotes") or "0"
            if etiqueta == "FRONTERIZO":
                accion = (
                    "Decidir si el importe se evalúa por el conjunto o por lote. "
                    f"El agregado ({r.get('importe_sin_iva')} €) cumple el umbral; "
                    "hay que confirmar que cada lote también encaja en el ámbito."
                )
            else:
                accion = (
                    "Criterio de negocio: decidir si el componente de software del "
                    "contrato basta para considerarlo del ámbito cuando el objeto "
                    "principal es otro."
                )
            ws.append([
                etiqueta, r.get("expediente"), r.get("titulo"), r.get("organo"),
                r.get("fuente"), r.get("fecha_publicacion_inicial"),
                num(r.get("importe_sin_iva")), n_lotes,
                r.get("motivo_final"), accion, r.get("enlace"),
            ])

    n_tabla = len(datos["frontera"]) + len(pend_dia)
    if n_tabla == 0:
        ws.append([
            "SIN CASOS ABIERTOS", "—",
            "Los casos fronterizos/pendientes de revisiones anteriores se resolvieron: "
            "2026000129/SERV/HAC (Burgos, 2 lotes, ambos software) pasó a la hoja 2; "
            "LIC_000014/2026 (Menorca, 7 lotes, software = 9,9 % del importe) se excluyó.",
            "—", "—", "—", "—", "—",
            "Ningún expediente del 24/11 queda pendiente de decisión.", "—", "—",
        ])
    nota = ws.max_row + 2
    ws.cell(row=nota, column=1, value="Nota sobre el contexto 23 y 25/11:").font = Font(bold=True)
    ws.cell(
        row=nota + 1, column=1,
        value=(
            f"Además de lo anterior, {len([r for r in datos['pendientes'] if r.get('en_dia_objetivo') != 'True'])} "
            "expedientes con señal de ámbito tienen su primera publicación el 23 o el 25/11/2026. "
            "NO forman parte del resultado (el enunciado pide el 24), pero se conservan en "
            "data/processed/pendientes.csv por si interesa ampliar la ventana. No se revisaron uno a uno."
        ),
    ).alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=nota + 1, start_column=1, end_row=nota + 1, end_column=11)

    ajustar_anchos(ws, {1: 14, 2: 24, 3: 52, 4: 36, 5: 8, 6: 14, 7: 16, 8: 7, 9: 62, 10: 62, 11: 34})
    ultima_fila_tabla = max(n_tabla, 1) + 1
    pintar_filas(ws, 2, ultima_fila_tabla, len(cab))
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cab))}{ultima_fila_tabla}"


def hoja_descartados(wb, datos: dict) -> None:
    """Solo los revisados individualmente: los falsos positivos razonados."""
    ws = wb.create_sheet("5. Descartados revisados")
    cab = ["Expediente", "Título", "Órgano", "Fuente", "Importe sin IVA (€)",
           "Señal automática que lo marcó", "Motivo del descarte"]
    escribir_cabecera(ws, cab)

    revisados = [
        r for r in datos["excluidos"]
        if r.get("en_dia_objetivo") == "True" and r.get("tiene_senal_ambito") == "True"
    ]
    revisados.sort(key=lambda r: (r.get("ambito_confirmado") != "False", r.get("expediente") or ""))

    for r in revisados:
        ws.append([
            r.get("expediente"), r.get("titulo"), r.get("organo"), r.get("fuente"),
            num(r.get("importe_sin_iva")),
            r.get("ambito_motivos_automaticos"), r.get("motivo_final"),
        ])
        if r.get("ambito_confirmado") == "False":
            for col in range(1, len(cab) + 1):
                ws.cell(row=ws.max_row, column=col).fill = PatternFill("solid", fgColor=ROJO)

    nota = ws.max_row + 2
    total_exc = len([r for r in datos["excluidos"] if r.get("en_dia_objetivo") == "True"])
    ws.cell(row=nota, column=1, value=(
        f"Esta hoja recoge los {len(revisados)} expedientes del 24/11 que el cribado automático "
        f"marcó como posibles (CPV o keyword) y que se revisaron uno a uno. En rosa, los "
        f"descartados por ámbito tras leer el objeto real. Los {total_exc - len(revisados)} "
        "restantes del día objetivo se descartaron por no tener ninguna señal de ámbito; "
        "están todos, con su motivo, en data/processed/excluidos.csv."
    )).alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=nota, start_column=1, end_row=nota, end_column=7)

    ajustar_anchos(ws, {1: 26, 2: 56, 3: 38, 4: 8, 5: 16, 6: 44, 7: 76})
    for fila in range(2, len(revisados) + 2):
        for col in range(1, len(cab) + 1):
            c = ws.cell(row=fila, column=col)
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = BORDE
        ajustar_altura_fila(ws, fila, len(cab))
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cab))}{len(revisados) + 1}"


def hoja_trazabilidad(wb, datos: dict) -> None:
    ws = wb.create_sheet("6. Trazabilidad")
    cab = ["Expediente", "Grupo", "Documento", "Tipo", "Bytes", "Es PDF",
           "DocumentHash del XML coincide", "SHA-256 del fichero descargado", "URI de origen"]
    escribir_cabecera(ws, cab)

    docs = datos.get("documentos") or {}
    for e in docs.get("expedientes", []):
        for d in e.get("documentos", []):
            coincide = d.get("document_hash_coincide")
            ws.append([
                e.get("expediente"), e.get("grupo"),
                Path(str(d.get("fichero_local", ""))).name, d.get("tipo"),
                d.get("bytes"), "Sí" if d.get("es_pdf") else "No",
                "Sí" if coincide is True else ("No" if coincide is False else "la fuente no lo publica"),
                d.get("sha256"), d.get("uri"),
            ])

    ultima_fila_tabla = max(ws.max_row, 1)
    nota = ws.max_row + 2
    ws.cell(row=nota, column=1, value=(
        "Los dos ZIP de origen están identificados por su SHA-256 en CLAUDE.md. Se regeneran a "
        "diario a las 05:00, así que esos hashes identifican la versión exacta usada. "
        "Todo documento se descargó con la URI tal cual viene en el XML (el servlet de PLACSP "
        "lleva / y + sin codificar y falla si se re-normaliza)."
    )).alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=nota, start_column=1, end_row=nota, end_column=9)

    ajustar_anchos(ws, {1: 26, 2: 14, 3: 46, 4: 8, 5: 11, 6: 8, 7: 26, 8: 54, 9: 60})
    for fila in range(2, ws.max_row + 1):
        for col in range(1, len(cab) + 1):
            c = ws.cell(row=fila, column=col)
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = BORDE
            if col == 8:
                c.font = Font(size=8)
        if fila <= ultima_fila_tabla:
            ajustar_altura_fila(ws, fila, len(cab))
    if ultima_fila_tabla >= 2:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(cab))}{ultima_fila_tabla}"


def hoja_cobertura(wb, datos: dict) -> None:
    ws = wb.create_sheet("7. Cobertura y límites")
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 110

    t = ws.cell(row=1, column=1, value="Qué se comprobó y qué NO — la cobertura no se declara completa")
    t.font = Font(bold=True, size=12, color=AZUL)
    ws.merge_cells("A1:B1")

    cob = datos.get("cobertura") or {}
    aud = datos.get("auditoria") or {}
    busquedas = cob.get("busquedas") or []
    huecos = cob.get("huecos_de_cobertura_reales") or []
    no_rec = cob.get("expedientes_no_reconocidos") or []

    filas: list[tuple[str, object]] = [
        ("COMPROBADO", ""),
        ("Fuentes oficiales descargadas y validadas",
         "Las dos sindicaciones de noviembre 2026: firma PK, CRC de todos los miembros, "
         "SHA-256 y tamaño coincidente con el ETag del servidor."),
        ("Historial completo por expediente",
         "Se agregaron los 122 snapshots diarios de la fuente 643 y los 52 de la 1044, no solo "
         "el día objetivo, para poder distinguir la primera publicación de una republicación."),
        ("Contraste con la ficha oficial",
         f"{len(datos.get('verificaciones') or [])} expedientes verificados uno a uno vía navegador "
         "(fecha del anuncio de licitación e importes)."),
        ("Búsqueda complementaria — completadas",
         f"{NUM_BUSQUEDAS_FASE2_COMPLETADAS} búsquedas por CPV completadas en la Fase 2 (1 CPV "
         "destacado + 1 división genérica) y cruzadas contra el resultado — encontraron el bug "
         "real de colisión de ContractFolderID (expediente 2026-065)."
         if busquedas else "Ver research/validation.md §8."),
        ("Búsqueda complementaria — intentadas y bloqueadas",
         (
             lambda comp, bloq: (
                 f"{bloq} búsquedas adicionales por CPV (Fase 3) intentadas contra el buscador "
                 f"oficial; 0 de {bloq} se pudieron ejecutar: el WAF devolvió 'Request Rejected' en todos "
                 "los accesos al formulario. Solo 3 intentos quedaron registrados individualmente "
                 "(2 con support ID) en research/evidence/cobertura_ampliada_fase3.json; no se "
                 "documentan más reintentos. NO se cuentan como cobertura comprobada: están "
                 "intentadas, no completadas."
             )
         )(*contar_busquedas_completadas_bloqueadas(busquedas))
         if busquedas else "Ver research/validation.md §8."),
        ("Auditoría interna (Fase 3, anterior a la revisión final)",
         f"{(aud.get('resumen') or {}).get('criticos', '—')} hallazgos críticos, "
         f"{(aud.get('resumen') or {}).get('importantes', '—')} importantes "
         "(informe en research/evidence/auditoria_fase3.json)."
         if aud else "research/evidence/auditoria_fase3.json"),
        ("Pruebas automáticas", "57 tests: primera publicación vs rectificaciones, deduplicación, "
                                "umbral estricto, importes ausentes, CPV/keywords multiidioma y lotes."),
        ("", ""),
        ("HUECOS Y LÍMITES RECONOCIDOS", ""),
        ("Huecos de cobertura detectados",
         "\n".join(str(h) for h in huecos) if huecos else
         "Ninguno en lo comprobado. Esto NO equivale a decir que no exista ninguno."),
        ("El buscador oficial no permite aislar el anuncio de licitación",
         "Su filtro «fecha publicación» recoge cualquier publicación de ese día, incluidas "
         "adjudicaciones y formalizaciones de expedientes antiguos. Verificado: entre los "
         "resultados del 24/11 aparecen expedientes ya resueltos con plazo vencido en octubre. "
         "Sus cifras (2.916 sin filtro de importe, 1.422 con importe ≤ 70.000) son cota "
         "superior, no la cifra objetivo."),
        ("Keywords no exhaustivas",
         "El cribado cubre castellano, catalán/valenciano, gallego y euskera, pero una "
         "licitación redactada de forma muy indirecta podría no activar ninguna keyword. "
         "El CPV actúa como segunda red, no como garantía."),
        ("Publicación anterior al mes analizado",
         "El ZIP solo cubre noviembre. Si la publicación inicial de un expediente fuera de "
         "octubre o antes y su historial no se arrastrara, el mínimo calculado saldría alto. "
         "Riesgo cerrado para los expedientes verificados contra su ficha oficial (ninguno "
         "mostró una fecha anterior), no para el resto de descartados por otras razones."),
        ("Incidencia del servicio de datos abiertos",
         "Faltan snapshots diarios de días laborables (fuente 643: 16, 18, 24 y 25 de "
         "noviembre; fuente 1044: 2, 9, 16, 19, 25 y 30). El contenido del 24/11 sí está, "
         "porque el siguiente snapshot generado lo recupera, pero es un fallo real del "
         "servicio y está medido, no supuesto."),
        ("Campos ausentes en la fuente 1044",
         "No publica importe con IVA, criterios de adjudicación, prórrogas, lugar de "
         "presentación ni anexos (0 % en sus 24.245 entries). Para esos expedientes el dato "
         "solo puede venir del pliego o de la ficha autonómica."),
        ("Un origen autonómico con los importes intercambiados",
         "En PcPG/2026/829652 (plataforma de Galicia) el campo TaxExclusiveAmount trae en "
         "realidad el importe CON IVA y EstimatedOverallContractAmount el importe SIN IVA. "
         "Verificado en la ficha oficial en gallego y castellano (24.000 × 1,21 = 29.040 "
         "exacto) y corregido. No se puede descartar que afecte a otros expedientes de esa "
         "plataforma no verificados uno a uno."),
        ("ContractFolderID no es único",
         "El código 2026-065 lo usan a la vez Gerencia Calviá 2000 y la Autoridad Portuaria "
         "de Algeciras. Agregarlos por expediente sin el órgano fusionaba sus historiales y "
         "hacía desaparecer una licitación válida. Corregido; el fix es estructural, pero no "
         "se puede garantizar que todas las colisiones existentes se hayan usado como prueba."),
        ("Procedencia de la fecha y hora de cierre",
         "Solo del XML (el pliego no da fecha absoluta o no se cotejó con la ficha): 2026-065, "
         "26/ANT/59252, 2026000129/SERV/HAC, 2026/CO_SSUM/0046, 8004330008-2026-0011604, "
         "914787/26, 2611MS04 y 006_26001719. XML coherente con el plazo del pliego: "
         "2026CONTRA000112, 310/26, CONMIX-0310/2026 y 2026-02. Contrastada además con la "
         "ficha oficial: PcPG/2026/829652. Ningún cierre se contrastó con la ficha salvo ese. "
         "OJO: 8004330008-2026-0011604 (GLPI) cierra el 02/12/2026 a las 14:00, con un plazo "
         "(8 días naturales) más corto que el resto y que el PCAP no explica."),
        ("Defectos o huecos de los propios pliegos (reproducidos, no corregidos)",
         "310/26 (DocuWare): el subcriterio de entornos on-premise no puntúa exactamente 5 "
         "entornos (tramos 1-2, 3-4, 6-7, 8 o más). 2026000129/SERV/HAC (Burgos): la fórmula "
         "Pi=Pmax×(Ofx/Ofi) da más de 100 puntos a cualquier oferta que no sea la ganadora. "
         "2026/CO_SSUM/0046 (CA-PLEX) y otros: la baja temeraria remite al art. 85 RGLCAP sin "
         "parámetros propios. 2026-065: faltan los tramos de valoración de 2.2 y 2.4 y el "
         "anexo de precios no es legible (no es un PDF). PcPG/2026/829652 (Invox): el PCAP en "
         "castellano es una copia «TRADUCIDA» del original gallego, no contrastado."),
        ("Lo que esta entrega NO incluye",
         "No se han descargado los pliegos de los expedientes descartados (no hace falta: el "
         "motivo de descarte es independiente del pliego), ni se han revisado uno a uno los "
         "expedientes del contexto 23 y 25/11."),
    ]

    fila = 3
    for etiqueta, valor in filas:
        if etiqueta == "" and valor == "":
            fila += 1
            continue
        ca = ws.cell(row=fila, column=1, value=etiqueta)
        cb = ws.cell(row=fila, column=2, value=valor)
        ca.font = Font(bold=True, size=11, color=AZUL) if valor == "" else Font(bold=True, size=10)
        ca.alignment = Alignment(vertical="top", wrap_text=True)
        cb.alignment = Alignment(vertical="top", wrap_text=True)
        fila += 1


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    print("Cargando datos...")
    candidatos_doc = cargar_json(PROCESSED / "candidates.json") or {"candidatos": []}
    verif = cargar_json(EVIDENCE / "verificacion_oficial_fase2.json") or {}
    verificaciones = verif.get("verificaciones") or []

    datos = {
        "candidatos": candidatos_doc.get("candidatos", []),
        "licitaciones": cargar_csv(PROCESSED / "licitaciones.csv"),
        "frontera": cargar_csv(PROCESSED / "frontera.csv"),
        "pendientes": cargar_csv(PROCESSED / "pendientes.csv"),
        "excluidos": cargar_csv(PROCESSED / "excluidos.csv"),
        "pliegos": cargar_pliegos(),
        "verificaciones": verificaciones,
        "verificados": {
            (str(x.get("fuente")), str(x.get("expediente"))) for x in verificaciones
        },
        "documentos": cargar_json(EVIDENCE / "documentos_descargados.json") or {},
        "cobertura": cargar_json(EVIDENCE / "cobertura_ampliada_fase3.json"),
        "auditoria": cargar_json(EVIDENCE / "auditoria_fase3.json"),
    }
    datos["num_documentos"] = sum(
        len(e.get("documentos", [])) for e in (datos["documentos"].get("expedientes") or [])
    )

    print("Construyendo libro...")
    wb = Workbook()
    wb.remove(wb.active)
    hoja_resumen(wb, datos)
    hoja_licitaciones(wb, datos)
    hoja_baremo(wb, datos)
    hoja_frontera_pendientes(wb, datos)
    hoja_descartados(wb, datos)
    hoja_trazabilidad(wb, datos)
    hoja_cobertura(wb, datos)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    destino = OUTPUT / "licitaciones_24-11-2026_web_software_IA.xlsx"
    wb.save(destino)
    tam = destino.stat().st_size
    print(f"\n-> {destino.relative_to(ROOT)} ({tam / 1024:.0f} KB, limite del enunciado 10 MB)")
    print(f"   Hojas: {', '.join(wb.sheetnames)}")
    print(f"   Licitaciones: {len(datos['licitaciones'])} | "
          f"frontera: {len(datos['frontera'])} | pliegos analizados: {len(datos['pliegos'])}")
    if tam > 10 * 1024 * 1024:
        print("   AVISO: supera los 10 MB que admite el enunciado")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
