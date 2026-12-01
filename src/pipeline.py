"""Fase 2 — Pipeline de extracción y filtrado de candidatos.

Reutiliza los ZIP ya descargados y verificados en la Fase 1 (`data/raw/`,
ver `research/sources.md`). No vuelve a descargar nada.

Para cada expediente, agrega su historial completo a lo largo de TODOS los
snapshots diarios del mes (no solo el día objetivo), porque la fecha de
publicación inicial solo puede determinarse mirando el historial de anuncios
`DOC_CN` — ver la regla documentada en `inspect_sources.py` y en `CLAUDE.md`:

    fecha_publicacion_inicial(expediente) =
        min(IssueDate) de todos los ValidNoticeInfo[NoticeTypeCode=DOC_CN]
        del expediente, agregando TODOS los snapshots del mes.

Salida: `data/processed/candidates.json`, el dossier completo y auditable de
todos los expedientes cuya primera publicación cae en la ventana 23-25/11/2026
(ambito amplio, deduplicados dentro de cada fuente y entre fuentes, con los
campos crudos + las señales automáticas de ámbito tecnológico e importe).

Este fichero es la ENTRADA de la clasificación manual (`src/clasificar.py`),
no el resultado final.

Uso:
    python src/pipeline.py                 # ambas fuentes
    python src/pipeline.py --only 643
    python src/pipeline.py --max-files 5    # prueba rapida
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))

from inspect_sources import (  # noqa: E402
    AT,
    ATOM,
    CAC,
    CACP,
    CBC,
    CBCP,
    DIA_OBJETIVO,
    RAW_DIR,
    TIPO_LICITACION,
    VENTANA,
    ZIPS,
    numero,
    texto,
)
import criterios  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT / "data" / "processed"
EVIDENCE_DIR = ROOT / "research" / "evidence"


# ---------------------------------------------------------------------------
# Extracción de un entry completo (no solo estadísticas, como en Fase 1)
# ---------------------------------------------------------------------------


def _party_ids(party: ET.Element | None) -> dict[str, str | None]:
    ids: dict[str, str | None] = {"DIR3": None, "NIF": None, "ID_PLATAFORMA": None}
    if party is None:
        return ids
    for pid in party.findall(f"{{{CAC}}}PartyIdentification"):
        id_elem = pid.find(f"{{{CBC}}}ID")
        if id_elem is None:
            continue
        esquema = id_elem.get("schemeName")
        if esquema in ids:
            ids[esquema] = texto(id_elem)
    return ids


def _jerarquia_organo(party_located: ET.Element | None) -> list[str]:
    """Sube por ParentLocatedParty y devuelve la cadena jerarquica."""
    niveles: list[str] = []
    actual = party_located
    visto = 0
    while actual is not None and visto < 8:
        nombre = texto(actual.find(f"{{{CAC}}}PartyName/{{{CBC}}}Name"))
        if nombre:
            niveles.append(nombre)
        actual = actual.find(f"{{{CACP}}}ParentLocatedParty")
        visto += 1
    return niveles


def _extraer_lote(lote_elem: ET.Element) -> dict[str, object]:
    lote_id = texto(lote_elem.find(f"{{{CBC}}}ID"))
    pp = lote_elem.find(f"{{{CAC}}}ProcurementProject")
    nombre = cpvs = None
    sin_iva = con_iva = None
    if pp is not None:
        nombre = texto(pp.find(f"{{{CBC}}}Name"))
        budget = pp.find(f"{{{CAC}}}BudgetAmount")
        if budget is not None:
            sin_iva = numero(budget.find(f"{{{CBC}}}TaxExclusiveAmount"))
            con_iva = numero(budget.find(f"{{{CBC}}}TotalAmount"))
        cpvs = [
            texto(c.find(f"{{{CBC}}}ItemClassificationCode"))
            for c in pp.findall(f"{{{CAC}}}RequiredCommodityClassification")
        ]
        cpvs = [c for c in cpvs if c]
    return {
        "id_lote": lote_id,
        "nombre": nombre,
        "cpv": cpvs or [],
        "importe_sin_iva": sin_iva,
        "importe_con_iva": con_iva,
    }


def _extraer_criterio(c: ET.Element) -> dict[str, object]:
    return {
        "tipo": texto(c.find(f"{{{CBC}}}AwardingCriteriaTypeCode")),
        "subtipo": texto(c.find(f"{{{CBC}}}AwardingCriteriaSubTypeCode")),
        "descripcion": texto(c.find(f"{{{CBC}}}Description")),
        "ponderacion": numero(c.find(f"{{{CBC}}}WeightNumeric")),
    }


def _extraer_documento(d: ET.Element) -> dict[str, object]:
    ref = d.find(f".//{{{CAC}}}ExternalReference")
    uri = hash_ = None
    if ref is not None:
        uri = texto(ref.find(f"{{{CBC}}}URI"))
        hash_ = texto(ref.find(f"{{{CBC}}}DocumentHash"))
    return {"id": texto(d.find(f"{{{CBC}}}ID")), "uri": uri, "hash": hash_}


def extraer_entry(entry: ET.Element, fichero: str) -> dict[str, object] | None:
    """Extrae el dossier completo de un <entry>. None si no tiene ContractFolderStatus."""
    cfs = entry.find(f"{{{CACP}}}ContractFolderStatus")
    if cfs is None:
        return None

    expediente = texto(cfs.find(f"{{{CBC}}}ContractFolderID"))
    estado = texto(cfs.find(f"{{{CBCP}}}ContractFolderStatusCode"))
    updated = texto(entry.find(f"{{{ATOM}}}updated"))

    party_located = cfs.find(f".//{{{CACP}}}LocatedContractingParty")
    party = party_located.find(f"{{{CAC}}}Party") if party_located is not None else None
    organo = texto(party.find(f"{{{CAC}}}PartyName/{{{CBC}}}Name")) if party is not None else None
    organo_ids = _party_ids(party)
    jerarquia = _jerarquia_organo(party_located)

    # fechas de publicacion por tipo de anuncio (solo lo necesario: DOC_CN).
    fechas_doc_cn: set[str] = set()
    todos_los_avisos: list[dict[str, str | None]] = []
    for vni in cfs.findall(f"{{{CACP}}}ValidNoticeInfo"):
        tipo = texto(vni.find(f"{{{CBCP}}}NoticeTypeCode")) or "(sin_tipo)"
        for issue in vni.iter(f"{{{CBC}}}IssueDate"):
            fecha = texto(issue)
            if fecha:
                todos_los_avisos.append({"tipo": tipo, "fecha": fecha})
                if tipo == TIPO_LICITACION:
                    fechas_doc_cn.add(fecha)

    pp = cfs.find(f"{{{CAC}}}ProcurementProject")
    objeto = descripcion = None
    cpvs: list[str] = []
    sin_iva = con_iva = estimado = None
    duracion = None
    lugar = None
    if pp is not None:
        objeto = texto(pp.find(f"{{{CBC}}}Name"))
        descripcion = texto(pp.find(f"{{{CBC}}}Description"))
        budget = pp.find(f"{{{CAC}}}BudgetAmount")
        if budget is not None:
            sin_iva = numero(budget.find(f"{{{CBC}}}TaxExclusiveAmount"))
            con_iva = numero(budget.find(f"{{{CBC}}}TotalAmount"))
            estimado = numero(budget.find(f"{{{CBC}}}EstimatedOverallContractAmount"))
        cpvs = [
            texto(c.find(f"{{{CBC}}}ItemClassificationCode"))
            for c in pp.findall(f"{{{CAC}}}RequiredCommodityClassification")
        ]
        cpvs = [c for c in cpvs if c]
        periodo = pp.find(f"{{{CAC}}}PlannedPeriod")
        medida = periodo.find(f"{{{CBC}}}DurationMeasure") if periodo is not None else None
        if medida is not None:
            duracion = {"valor": texto(medida), "unidad": medida.get("unitCode")}
        rl = pp.find(f"{{{CAC}}}RealizedLocation")
        if rl is not None:
            lugar = {
                "subentidad": texto(rl.find(f"{{{CBC}}}CountrySubentity")),
                "nuts": texto(rl.find(f".//{{{CBC}}}CountrySubentityCode")),
            }

    lotes = [_extraer_lote(lote) for lote in cfs.findall(f"{{{CAC}}}ProcurementProjectLot")]
    criterios_adj = [
        _extraer_criterio(c) for c in cfs.findall(f".//{{{CAC}}}AwardingCriteria")
    ]
    pcap = [_extraer_documento(d) for d in cfs.findall(f".//{{{CAC}}}LegalDocumentReference")]
    ppt = [_extraer_documento(d) for d in cfs.findall(f".//{{{CAC}}}TechnicalDocumentReference")]
    anexos = [
        _extraer_documento(d) for d in cfs.findall(f".//{{{CAC}}}AdditionalDocumentReference")
    ]
    tiene_prorroga = len(cfs.findall(f".//{{{CAC}}}ContractExtension")) > 0

    limite = cfs.find(f".//{{{CAC}}}TenderSubmissionDeadlinePeriod")
    limite_dict = None
    if limite is not None:
        limite_dict = {
            "fecha": texto(limite.find(f"{{{CBC}}}EndDate")),
            "hora": texto(limite.find(f"{{{CBC}}}EndTime")),
        }

    recipient = cfs.find(f".//{{{CAC}}}TenderRecipientParty")
    lugar_presentacion = (
        texto(recipient.find(f"{{{CBC}}}EndpointID")) if recipient is not None else None
    )

    enlace_elem = entry.find(f"{{{ATOM}}}link")

    return {
        "expediente": expediente,
        "atom_id": texto(entry.find(f"{{{ATOM}}}id")),
        "estado": estado,
        "atom_updated": updated,
        "titulo": texto(entry.find(f"{{{ATOM}}}title")),
        "enlace": enlace_elem.get("href") if enlace_elem is not None else None,
        "organo": organo,
        "organo_dir3": organo_ids["DIR3"],
        "organo_nif": organo_ids["NIF"],
        "organo_id_plataforma": organo_ids["ID_PLATAFORMA"],
        "organo_jerarquia": jerarquia,
        "objeto": objeto,
        "descripcion": descripcion,
        "cpv": cpvs,
        "importe_sin_iva": sin_iva,
        "importe_con_iva": con_iva,
        "valor_estimado": estimado,
        "duracion": duracion,
        "lugar_ejecucion": lugar,
        "lugar_presentacion": lugar_presentacion,
        "limite_presentacion": limite_dict,
        "criterios_adjudicacion": criterios_adj,
        "tiene_prorroga": tiene_prorroga,
        "lotes": lotes,
        "pcap": pcap,
        "ppt": ppt,
        "anexos": anexos,
        "avisos": todos_los_avisos,
        "fechas_doc_cn_en_este_snapshot": sorted(fechas_doc_cn),
        "fichero_zip": fichero,
    }


# ---------------------------------------------------------------------------
# Agregación por expediente a lo largo de todos los snapshots del mes
# ---------------------------------------------------------------------------


def _clave_agregacion(dossier: dict) -> str | None:
    """Clave para agrupar snapshots del MISMO expediente real.

    HALLAZGO (verificado contra el buscador oficial, ver research/validation.md):
    `ContractFolderID` NO es globalmente único dentro de una misma fuente.
    Ejemplo real: el código "2026-065" lo usan a la vez "Gerencia Calviá 2000"
    (DOC_CN 2026-11-24) y "Presidencia de la Autoridad Portuaria de la Bahía
    de Algeciras" (DOC_CN 2026-08-25) en la fuente 643. Usar solo
    ContractFolderID como clave fusionaba sus historiales de DOC_CN, el
    mínimo resultante (agosto) sacaba al expediente de Calviá de la ventana
    de interés, y esa licitación desaparecía en silencio de candidates.json.

    La clave real es (ContractFolderID, órgano), igual que en `_clave_dedup`
    para la deduplicación entre fuentes. Si falta el expediente, se usa el
    atom:id como respaldo (no puede colisionar: es la URL de la entry).
    """
    exp = dossier.get("expediente")
    if exp:
        organo = (dossier.get("organo") or "").strip().upper()
        return f"{exp.strip().upper()}||{organo}"
    return dossier.get("atom_id")


def agregar_desde_dossiers(clave: str, dossiers: list[dict]) -> dict[str, dict]:
    """Agrega el historial por expediente a partir de dossiers YA EXTRAÍDOS.

    Es el núcleo testeable de `agregar_fuente`, separado del streaming/parseo
    del ZIP para poder probarlo con dossiers sintéticos (los que produce
    `extraer_entry` sobre un <entry> construido a mano — ver
    tests/test_pipeline.py). `dossiers` debe venir en orden cronológico de
    snapshot: el de un expediente que se repite "gana" el último.
    """
    registros: dict[str, dict] = {}
    doc_cn_global: dict[str, set[str]] = defaultdict(set)
    primera_aparicion: dict[str, str] = {}
    ultima_aparicion: dict[str, str] = {}
    num_apariciones: dict[str, int] = defaultdict(int)

    for dossier in dossiers:
        clave_exp = _clave_agregacion(dossier)
        if not clave_exp:
            continue
        fichero = dossier["fichero_zip"]
        registros[clave_exp] = dossier  # el ultimo visto gana
        num_apariciones[clave_exp] += 1
        if clave_exp not in primera_aparicion:
            primera_aparicion[clave_exp] = fichero
        ultima_aparicion[clave_exp] = fichero
        doc_cn_global[clave_exp] |= set(dossier["fechas_doc_cn_en_este_snapshot"])

    for clave_exp, dossier in registros.items():
        fechas = sorted(doc_cn_global[clave_exp])
        dossier["fuente"] = clave
        dossier["fechas_doc_cn_historico"] = fechas
        dossier["fecha_publicacion_inicial"] = fechas[0] if fechas else None
        dossier["num_apariciones_en_zip"] = num_apariciones[clave_exp]
        dossier["primer_snapshot_con_el_expediente"] = primera_aparicion[clave_exp]
        dossier["ultimo_snapshot_con_el_expediente"] = ultima_aparicion[clave_exp]
        dossier.pop("fechas_doc_cn_en_este_snapshot", None)
        dossier.pop("avisos", None)  # ya resumido en fechas_doc_cn_historico

    return registros


def agregar_fuente(clave: str, max_files: int | None = None) -> dict[str, dict]:
    """Recorre el ZIP en streaming y agrega el historial por expediente.

    Devuelve {clave_expediente: dossier}. clave_expediente es ContractFolderID
    si existe, o el atom:id como respaldo (igual que en Fase 1).
    """
    zip_path = RAW_DIR / ZIPS[clave]
    if not zip_path.exists():
        raise FileNotFoundError(
            f"No existe {zip_path}. Ya se descargo en la Fase 1 "
            "(ver research/sources.md); no hay que volver a descargar."
        )

    dossiers: list[dict] = []
    num_entries = 0
    num_tombstones = 0

    with zipfile.ZipFile(zip_path) as zf:
        nombres = sorted(zf.namelist())
        if max_files:
            nombres = nombres[:max_files]
        for i, nombre in enumerate(nombres, 1):
            antes = num_entries
            with zf.open(nombre) as fh:
                raiz: ET.Element | None = None
                for evento, dato in ET.iterparse(fh, events=("start", "end")):
                    if evento == "start":
                        if raiz is None:
                            raiz = dato
                        continue
                    if dato.tag == f"{{{ATOM}}}entry":
                        num_entries += 1
                        dossier = extraer_entry(dato, nombre)
                        dato.clear()
                        if raiz is not None:
                            raiz.clear()
                        if dossier is not None:
                            dossiers.append(dossier)
                    elif dato.tag == f"{{{AT}}}deleted-entry":
                        num_tombstones += 1
                        dato.clear()
                        if raiz is not None:
                            raiz.clear()
            print(
                f"[{clave}] {i}/{len(nombres)} {nombre} "
                f"(+{num_entries - antes}, total entries {num_entries})",
                flush=True,
            )

    registros = agregar_desde_dossiers(clave, dossiers)
    print(
        f"[{clave}] total entries procesados: {num_entries} "
        f"(tombstones: {num_tombstones}) -> {len(registros)} expedientes distintos",
        flush=True,
    )
    return registros


# ---------------------------------------------------------------------------
# Deduplicación entre fuentes
# ---------------------------------------------------------------------------


def _clave_dedup(dossier: dict) -> tuple[str, str]:
    exp = (dossier.get("expediente") or "").strip().upper()
    org = (dossier.get("organo") or "").strip().upper()
    return (exp, org)


def deduplicar(registros_643: dict[str, dict], registros_1044: dict[str, dict]) -> list[dict]:
    """Combina las dos fuentes. Prioriza 643 (CODICE mas completo) en empate.

    Un duplicado NO se descarta: se marca con `duplicado_de` y queda fuera del
    recuento de candidatos, pero sigue en candidates.json para auditoria.
    """
    vistos: dict[tuple[str, str], dict] = {}
    salida: list[dict] = []

    for clave_exp, dossier in registros_643.items():
        k = _clave_dedup(dossier)
        dossier["duplicado_de"] = None
        vistos[k] = dossier
        salida.append(dossier)

    duplicados_exactos = 0
    for clave_exp, dossier in registros_1044.items():
        k = _clave_dedup(dossier)
        if k in vistos:
            duplicados_exactos += 1
            dossier["duplicado_de"] = f"643:{vistos[k]['expediente']}"
        else:
            dossier["duplicado_de"] = None
        salida.append(dossier)

    print(f"[dedup] duplicados exactos (expediente+organo) entre 643 y 1044: {duplicados_exactos}")
    return salida


# ---------------------------------------------------------------------------
# Señales automáticas: ámbito tecnológico e importe
# ---------------------------------------------------------------------------


def anotar_senales(dossier: dict) -> None:
    """Añade al dossier las señales automáticas (ámbito, importe, ventana).

    No decide inclusión/exclusión: eso lo hace la revisión manual
    (`src/clasificar.py`). Aquí solo se calculan las señales objetivas.
    """
    fecha = dossier.get("fecha_publicacion_inicial")
    dossier["en_dia_objetivo"] = fecha == DIA_OBJETIVO
    dossier["en_ventana_contexto"] = fecha in VENTANA if fecha else False

    cpv_top = dossier.get("cpv") or []
    cpv_lotes = [c for lote in dossier.get("lotes") or [] for c in (lote.get("cpv") or [])]
    cpv_todos = list(dict.fromkeys(cpv_top + cpv_lotes))  # unión, sin duplicar

    textos_lotes = [lote.get("nombre") for lote in dossier.get("lotes") or []]
    motivos = criterios.motivos_ambito(
        cpv_todos, dossier.get("titulo"), dossier.get("objeto"), dossier.get("descripcion"),
        *textos_lotes,
    )
    dossier["cpv_todos_incl_lotes"] = cpv_todos
    dossier["ambito_motivos_automaticos"] = motivos
    dossier["tiene_senal_ambito"] = bool(motivos)

    clase, motivo_importe = criterios.clasificar_importe(
        dossier.get("importe_sin_iva"), dossier.get("importe_con_iva"), dossier.get("valor_estimado")
    )
    dossier["importe_clase"] = clase
    dossier["importe_motivo"] = motivo_importe

    dossier["tiene_lotes"] = len(dossier.get("lotes") or []) > 0
    dossier["num_lotes"] = len(dossier.get("lotes") or [])


# ---------------------------------------------------------------------------
# Ejecución principal
# ---------------------------------------------------------------------------


def construir_candidatos(solo: str | None = None, max_files: int | None = None) -> list[dict]:
    inicio = time.time()
    claves = [solo] if solo else sorted(ZIPS)

    registros_por_fuente: dict[str, dict[str, dict]] = {}
    for clave in claves:
        registros_por_fuente[clave] = agregar_fuente(clave, max_files=max_files)

    if len(claves) == 2:
        combinados = deduplicar(registros_por_fuente["643"], registros_por_fuente["1044"])
    else:
        c = claves[0]
        for dossier in registros_por_fuente[c].values():
            dossier["duplicado_de"] = None
        combinados = list(registros_por_fuente[c].values())

    # Ventana amplia: toda la historia se agrega, pero solo se conservan como
    # "candidato" los expedientes cuya PRIMERA publicacion cae en la ventana
    # de interes 23-25/11/2026. El resto (miles de expedientes de todo
    # noviembre) no son relevantes para esta prueba y se descartan aqui para
    # no inflar candidates.json con datos que no hacen falta auditar.
    en_ventana = [d for d in combinados if d.get("fecha_publicacion_inicial") in VENTANA]

    for dossier in en_ventana:
        anotar_senales(dossier)

    duracion = time.time() - inicio
    print(
        f"\n[pipeline] {len(combinados)} expedientes combinados, "
        f"{len(en_ventana)} con primera publicacion en la ventana 23-25/11/2026 "
        f"({duracion:.1f} s)"
    )
    return en_ventana


def guardar(candidatos: list[dict], ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "generado_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "num_candidatos": len(candidatos),
        "ventana": list(VENTANA),
        "dia_objetivo": DIA_OBJETIVO,
        "nota": (
            "Dossier completo y amplio, SIN decision final todavia. "
            "La clasificacion en licitaciones/frontera/excluidos/pendientes "
            "la hace src/clasificar.py a partir de este fichero."
        ),
    }
    with ruta.open("w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "candidatos": candidatos}, fh, indent=2, ensure_ascii=False)
    try:
        destino = ruta.relative_to(ROOT)
    except ValueError:
        destino = ruta
    print(f"[pipeline] -> {destino}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", choices=sorted(ZIPS))
    ap.add_argument("--max-files", type=int, default=None)
    ap.add_argument(
        "--out", default=str(PROCESSED_DIR / "candidates.json"), help="fichero de salida"
    )
    args = ap.parse_args()

    candidatos = construir_candidatos(solo=args.only, max_files=args.max_files)
    guardar(candidatos, Path(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
