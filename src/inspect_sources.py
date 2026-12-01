"""Inspecciona en streaming los ZIP de sindicación de la PLACSP (Fase 1).

Objetivo: describir lo que los ficheros contienen REALMENTE y buscar indicios de
ausencia de datos alrededor del 24/11/2026. No produce el resultado de la
prueba, solo evidencia.

El ZIP de la fuente 643 descomprime a varios GB, así que nunca se extrae a
disco: cada miembro se abre con ZipFile.open() y se recorre con iterparse
liberando memoria tras cada <entry>.


CÓMO SE DETERMINA LA FECHA DE PUBLICACIÓN INICIAL
-------------------------------------------------
Hay tres candidatos y dos son trampas:

1. `atom:entry/updated` -> TRAMPA. Es la última actualización del expediente.
   Verificado: un entry con updated = 2026-11-30 correspondía a una
   adjudicación del 2026-10-21.

2. Un `IssueDate` cualquiera de `ValidNoticeInfo[NoticeTypeCode=DOC_CN]`
   -> TRAMPA TAMBIÉN. Un expediente acumula varios bloques DOC_CN cuando el
   anuncio de licitación se vuelve a publicar.

   Caso verificado, expediente 1223/2026 (Ayuntamiento de Galdakao):
     - snapshot del 21/11 -> DOC_CN = 2026-11-20
     - snapshot del 26/11 -> DOC_CN = 2026-11-20 y DOC_CN = 2026-11-24
   Su ficha oficial dice "Fecha de la primera publicación 20/11/2026 12:20" y
   "Fecha de la última publicación 24/11/2026 14:21". Tomar cualquier DOC_CN
   lo habría contado como publicado el 24/11, que es falso.

3. `min(IssueDate)` sobre TODOS los bloques DOC_CN del expediente, agregando
   todos los snapshots del mes -> CORRECTO. Para 1223/2026 da 2026-11-20, que
   coincide con la ficha oficial.

Riesgo residual: si la publicación inicial fuera anterior al mes del ZIP y el
último snapshot no arrastrase la historia completa, el mínimo saldría alto. Se
observó que la historia sí se acumula, pero por eso el resultado definitivo
debe verificarse expediente a expediente contra la fuente oficial.


Uso:
    python src/inspect_sources.py                # ambas fuentes si están
    python src/inspect_sources.py --only 1044
    python src/inspect_sources.py --max-files 5  # prueba rápida
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
import time
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
EVIDENCE_DIR = ROOT / "research" / "evidence"
SAMPLES_DIR = ROOT / "research" / "samples"

ATOM = "http://www.w3.org/2005/Atom"
CBC = "urn:dgpe:names:draft:codice:schema:xsd:CommonBasicComponents-2"
CAC = "urn:dgpe:names:draft:codice:schema:xsd:CommonAggregateComponents-2"
CACP = "urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonAggregateComponents-2"
CBCP = "urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonBasicComponents-2"
AT = "http://purl.org/atompub/tombstones/1.0"

ZIPS = {
    "643": "licitacionesPerfilesContratanteCompleto3_202611.zip",
    "1044": "PlataformasAgregadasSinMenores_202611.zip",
}

# Anuncio de licitación: el tipo que marca la publicación de la licitación.
TIPO_LICITACION = "DOC_CN"

DIA_OBJETIVO = "2026-11-24"
VENTANA = ("2026-11-23", "2026-11-24", "2026-11-25")
MES = "2026-11"

CAMPOS_COBERTURA = (
    "con_ContractFolderID",
    "con_ValidNoticeInfo",
    "con_BudgetAmount",
    "con_TaxExclusiveAmount",
    "con_TotalAmount",
    "con_EstimatedOverallContractAmount",
    "con_CPV",
    "con_ProcurementProject_Name",
    "con_ProcurementProject_Description",
    "con_DurationMeasure",
    "con_LegalDocumentReference_PCAP",
    "con_TechnicalDocumentReference_PPT",
    "con_AdditionalDocumentReference",
    "con_ProcurementProjectLot",
    "con_ContractExtension",
    "con_AwardingCriteria",
    "con_TenderSubmissionDeadlinePeriod",
    "con_TenderRecipientParty",
    "sin_ContractFolderStatus",
)


def texto(elem: ET.Element | None) -> str | None:
    if elem is None or elem.text is None:
        return None
    return elem.text.strip() or None


def numero(elem: ET.Element | None) -> float | None:
    """Convierte un importe. Un importe ausente es None, NUNCA 0."""
    valor = texto(elem)
    if valor is None:
        return None
    try:
        return float(valor)
    except ValueError:
        return None


class Acumulador:
    """Estadísticas de una fuente, alimentadas entry a entry."""

    def __init__(self, clave: str) -> None:
        self.clave = clave
        self.ficheros: list[dict[str, object]] = []
        self.namespaces: dict[str, str] = {}
        self.entries = 0
        self.deleted_entries = 0
        self.updated_min: str | None = None
        self.updated_max: str | None = None

        # tipo de anuncio -> fecha -> nº de bloques de anuncio. Inflado: cada
        # snapshot diario reedita el expediente completo.
        self.publicaciones: dict[str, Counter[str]] = defaultdict(Counter)
        self.tipos_anuncio: Counter[str] = Counter()
        self.estados: Counter[str] = Counter()
        self.cpv: Counter[str] = Counter()
        self.cpv_div: Counter[str] = Counter()
        self.unidades_duracion: Counter[str] = Counter()
        # Pre-sembrado a 0: un campo que nunca aparece es un dato tan relevante
        # como uno que sí aparece, y omitirlo del informe lo ocultaría.
        self.cobertura: Counter[str] = Counter({k: 0 for k in CAMPOS_COBERTURA})

        # expediente -> mínimo IssueDate visto en un DOC_CN = publicación
        # inicial. Un único string por expediente para que escale al ZIP grande.
        self.primera_doc_cn: dict[str, str] = {}
        # expediente -> todas las fechas DOC_CN, solo si alguna cae en la
        # ventana de interés (conjunto pequeño).
        self.doc_cn_ventana: dict[str, set[str]] = defaultdict(set)
        # expediente -> datos del snapshot más reciente, solo para la ventana.
        self.datos_ventana: dict[str, dict[str, object]] = {}

        self.muestras_guardadas: set[str] = set()

    # -- namespaces ---------------------------------------------------------
    def anotar_ns(self, prefijo: str, uri: str) -> None:
        self.namespaces.setdefault(prefijo or "(default)", uri)

    # -- entry --------------------------------------------------------------
    def procesar_entry(self, entry: ET.Element, fichero: str) -> None:
        self.entries += 1

        updated = texto(entry.find(f"{{{ATOM}}}updated"))
        if updated:
            if self.updated_min is None or updated < self.updated_min:
                self.updated_min = updated
            if self.updated_max is None or updated > self.updated_max:
                self.updated_max = updated

        cfs = entry.find(f"{{{CACP}}}ContractFolderStatus")
        if cfs is None:
            self.cobertura["sin_ContractFolderStatus"] += 1
            return

        expediente = texto(cfs.find(f"{{{CBC}}}ContractFolderID"))
        estado = texto(cfs.find(f"{{{CBCP}}}ContractFolderStatusCode"))
        if expediente:
            self.cobertura["con_ContractFolderID"] += 1
        if estado:
            self.estados[estado] += 1

        # --- fechas de publicación por tipo de anuncio ---------------------
        fechas_doc_cn: set[str] = set()
        vnis = cfs.findall(f"{{{CACP}}}ValidNoticeInfo")
        if vnis:
            self.cobertura["con_ValidNoticeInfo"] += 1
        for vni in vnis:
            tipo = texto(vni.find(f"{{{CBCP}}}NoticeTypeCode")) or "(sin_tipo)"
            self.tipos_anuncio[tipo] += 1
            for issue in vni.iter(f"{{{CBC}}}IssueDate"):
                fecha = texto(issue)
                if not fecha:
                    continue
                self.publicaciones[tipo][fecha] += 1
                if tipo == TIPO_LICITACION:
                    fechas_doc_cn.add(fecha)

        # Clave de agrupación: el expediente. Si falta, el id del atom.
        clave = expediente or texto(entry.find(f"{{{ATOM}}}id"))

        if clave and fechas_doc_cn:
            minimo = min(fechas_doc_cn)
            previo = self.primera_doc_cn.get(clave)
            if previo is None or minimo < previo:
                self.primera_doc_cn[clave] = minimo

        en_ventana = fechas_doc_cn & set(VENTANA)

        # --- proyecto: objeto, importes, CPV, duración ---------------------
        pp = cfs.find(f"{{{CAC}}}ProcurementProject")
        importes: dict[str, float | None] = {
            "TaxExclusiveAmount": None,
            "TotalAmount": None,
            "EstimatedOverallContractAmount": None,
        }
        cpvs: list[str] = []
        duracion: dict[str, object] | None = None
        objeto = None
        descripcion = None
        if pp is not None:
            objeto = texto(pp.find(f"{{{CBC}}}Name"))
            descripcion = texto(pp.find(f"{{{CBC}}}Description"))
            if objeto:
                self.cobertura["con_ProcurementProject_Name"] += 1
            if descripcion:
                self.cobertura["con_ProcurementProject_Description"] += 1
            budget = pp.find(f"{{{CAC}}}BudgetAmount")
            if budget is not None:
                self.cobertura["con_BudgetAmount"] += 1
                for campo in importes:
                    importes[campo] = numero(budget.find(f"{{{CBC}}}{campo}"))
                    if importes[campo] is not None:
                        self.cobertura[f"con_{campo}"] += 1
            for cls in pp.findall(f"{{{CAC}}}RequiredCommodityClassification"):
                codigo = texto(cls.find(f"{{{CBC}}}ItemClassificationCode"))
                if codigo:
                    cpvs.append(codigo)
                    self.cpv[codigo] += 1
                    self.cpv_div[codigo[:2]] += 1
            periodo = pp.find(f"{{{CAC}}}PlannedPeriod")
            medida = periodo.find(f"{{{CBC}}}DurationMeasure") if periodo is not None else None
            if medida is not None:
                unidad = medida.get("unitCode") or "(sin_unitCode)"
                self.unidades_duracion[unidad] += 1
                duracion = {"valor": texto(medida), "unitCode": unidad}
                self.cobertura["con_DurationMeasure"] += 1
        if cpvs:
            self.cobertura["con_CPV"] += 1

        # --- documentos y condiciones -------------------------------------
        pcap = cfs.findall(f".//{{{CAC}}}LegalDocumentReference")
        ppt = cfs.findall(f".//{{{CAC}}}TechnicalDocumentReference")
        anexos = cfs.findall(f".//{{{CAC}}}AdditionalDocumentReference")
        lotes = cfs.findall(f"{{{CAC}}}ProcurementProjectLot")
        extension = cfs.findall(f".//{{{CAC}}}ContractExtension")
        criterios = cfs.findall(f".//{{{CAC}}}AwardingCriteria")
        limite = cfs.find(f".//{{{CAC}}}TenderSubmissionDeadlinePeriod")
        recipient = cfs.find(f".//{{{CAC}}}TenderRecipientParty")

        # bool(Element) está deprecado en ElementTree, así que las listas se
        # miden por longitud y los elementos sueltos por `is not None`.
        for listado, nombre in (
            (pcap, "con_LegalDocumentReference_PCAP"),
            (ppt, "con_TechnicalDocumentReference_PPT"),
            (anexos, "con_AdditionalDocumentReference"),
            (lotes, "con_ProcurementProjectLot"),
            (extension, "con_ContractExtension"),
            (criterios, "con_AwardingCriteria"),
        ):
            if len(listado) > 0:
                self.cobertura[nombre] += 1
        if limite is not None:
            self.cobertura["con_TenderSubmissionDeadlinePeriod"] += 1
        if recipient is not None:
            self.cobertura["con_TenderRecipientParty"] += 1

        # --- expedientes con algún DOC_CN en la ventana de interés ---------
        if en_ventana and clave:
            self.doc_cn_ventana[clave] |= fechas_doc_cn
            anterior = self.datos_ventana.get(clave)
            # Se conserva el snapshot más reciente del expediente.
            if anterior is None or (updated or "") >= str(anterior.get("atom_updated") or ""):
                organo = None
                party = cfs.find(f".//{{{CACP}}}LocatedContractingParty")
                if party is not None:
                    organo = texto(party.find(f".//{{{CAC}}}PartyName/{{{CBC}}}Name"))
                enlace = entry.find(f"{{{ATOM}}}link")
                deadline = {}
                if limite is not None:
                    deadline = {
                        "EndDate": texto(limite.find(f"{{{CBC}}}EndDate")),
                        "EndTime": texto(limite.find(f"{{{CBC}}}EndTime")),
                    }
                self.datos_ventana[clave] = {
                    "fuente": self.clave,
                    "fichero_zip": fichero,
                    "expediente": expediente,
                    "estado": estado,
                    "titulo": texto(entry.find(f"{{{ATOM}}}title")),
                    "objeto": objeto,
                    "descripcion": descripcion,
                    "organo": organo,
                    "enlace": enlace.get("href") if enlace is not None else None,
                    "cpv": cpvs,
                    "importe_sin_iva": importes["TaxExclusiveAmount"],
                    "importe_con_iva": importes["TotalAmount"],
                    "valor_estimado": importes["EstimatedOverallContractAmount"],
                    "duracion": duracion,
                    "limite_presentacion": deadline or None,
                    "num_lotes": len(lotes),
                    "tiene_pcap": bool(pcap),
                    "tiene_ppt": bool(ppt),
                    "tiene_prorroga": bool(extension),
                    "num_criterios_adjudicacion": len(criterios),
                    "atom_updated": updated,
                    "atom_id": texto(entry.find(f"{{{ATOM}}}id")),
                }

        self._guardar_muestra(entry, pcap, ppt, lotes, extension)

    def _guardar_muestra(
        self,
        entry: ET.Element,
        pcap: list[ET.Element],
        ppt: list[ET.Element],
        lotes: list[ET.Element],
        extension: list[ET.Element],
    ) -> None:
        for etiqueta, condicion in (
            ("pcap_ppt", bool(pcap and ppt)),
            ("lotes", bool(lotes)),
            ("prorroga", bool(extension)),
        ):
            if condicion and etiqueta not in self.muestras_guardadas:
                self.muestras_guardadas.add(etiqueta)
                destino = SAMPLES_DIR / f"fuente_{self.clave}_{etiqueta}.xml"
                destino.write_bytes(ET.tostring(entry, encoding="utf-8"))
                return

    # -- análisis -----------------------------------------------------------
    def serie_publicaciones_iniciales(self) -> dict[str, int]:
        """Expedientes por fecha de PRIMERA publicación del anuncio (min DOC_CN)."""
        cuenta: Counter[str] = Counter()
        for fecha in self.primera_doc_cn.values():
            if fecha.startswith(MES):
                cuenta[fecha] += 1
        return dict(sorted(cuenta.items()))

    def clasificar_ventana(self) -> dict[str, list[dict[str, object]]]:
        """Separa los expedientes con DOC_CN en la ventana según su inicio real."""
        grupos: dict[str, list[dict[str, object]]] = {
            "publicacion_inicial_dia_objetivo": [],
            "publicacion_inicial_en_ventana": [],
            "republicacion_inicial_anterior": [],
        }
        for clave, datos in self.datos_ventana.items():
            primera = self.primera_doc_cn.get(clave)
            fila = dict(datos)
            fila["fechas_doc_cn"] = sorted(self.doc_cn_ventana[clave])
            fila["primera_publicacion_doc_cn"] = primera
            if primera == DIA_OBJETIVO:
                fila["motivo"] = "primera publicacion DOC_CN = 2026-11-24"
                grupos["publicacion_inicial_dia_objetivo"].append(fila)
            elif primera in VENTANA:
                fila["motivo"] = f"primera publicacion DOC_CN = {primera} (ventana de contexto)"
                grupos["publicacion_inicial_en_ventana"].append(fila)
            else:
                fila["motivo"] = (
                    f"tiene DOC_CN en la ventana pero su primera publicacion fue {primera}"
                )
                grupos["republicacion_inicial_anterior"].append(fila)
        return grupos

    def analisis_huecos(self) -> dict[str, object]:
        """Busca días de noviembre 2026 con actividad anómalamente baja.

        Se mide sobre expedientes cuya PRIMERA publicación DOC_CN cae ese día.
        No se fuerza ninguna conclusión: si no hay anomalía, se dice.
        """
        serie = self.serie_publicaciones_iniciales()
        laborables = {f: n for f, n in serie.items() if date.fromisoformat(f).weekday() < 5}
        if not laborables:
            return {"serie_diaria": serie, "diagnostico": "sin datos"}

        mediana = statistics.median(laborables.values())
        umbral = mediana * 0.5
        dias_mes = [f"{MES}-{d:02d}" for d in range(1, 31)]
        ausentes = [
            d for d in dias_mes if d not in serie and date.fromisoformat(d).weekday() < 5
        ]
        anomalos = {f: n for f, n in sorted(laborables.items()) if n < umbral}
        return {
            "metrica": "expedientes cuya PRIMERA publicacion DOC_CN cae ese dia",
            "serie_diaria": serie,
            "serie_diaria_bloques_anuncio_DOC_CN": {
                f: n
                for f, n in sorted(self.publicaciones[TIPO_LICITACION].items())
                if f.startswith(MES)
            },
            "mediana_dias_laborables": mediana,
            "umbral_anomalia_50pct": umbral,
            "dias_laborables_sin_ninguna_publicacion": ausentes,
            "dias_laborables_por_debajo_del_umbral": anomalos,
            "dia_objetivo": DIA_OBJETIVO,
            "conteo_dia_objetivo": serie.get(DIA_OBJETIVO, 0),
            "conteo_ventana": {d: serie.get(d, 0) for d in VENTANA},
            "diagnostico": (
                "anomalia detectada en el dia objetivo"
                if (DIA_OBJETIVO in anomalos or DIA_OBJETIVO in ausentes)
                else "sin anomalia medible en el dia objetivo"
            ),
        }

    def analisis_generacion(self) -> dict[str, object]:
        """Días de noviembre sin fichero diario de sindicación en el ZIP.

        Cada miembro se llama <feed>_YYYYMMDD_HHMMSS[_n].atom, donde la fecha es
        la de GENERACIÓN del snapshot. Si falta un día laborable, ese día el
        servicio no generó sindicación: es la huella de una incidencia.
        """
        generados: set[date] = set()
        horas: dict[str, list[str]] = defaultdict(list)
        for f in self.ficheros:
            m = re.search(r"_(\d{8})_(\d{6})", str(f["nombre"]))
            if not m:
                continue
            d = datetime.strptime(m.group(1), "%Y%m%d").date()
            generados.add(d)
            horas[d.isoformat()].append(m.group(2))

        faltan_lab: list[str] = []
        faltan_fin: list[str] = []
        for dia in range(1, 31):
            f = date(2026, 11, dia)
            if f in generados:
                continue
            (faltan_lab if f.weekday() < 5 else faltan_fin).append(f.isoformat())

        return {
            "dias_con_generacion": sorted(d.isoformat() for d in generados),
            "num_dias_con_generacion": len(generados),
            "dias_laborables_SIN_generacion": faltan_lab,
            "dias_fin_de_semana_sin_generacion": faltan_fin,
            "ficheros_por_dia": {k: sorted(v) for k, v in sorted(horas.items())},
            "falta_el_dia_siguiente_al_objetivo": "2026-11-25" in faltan_lab,
            "nota": (
                "Las publicaciones del 24/11 se sindican en el snapshot generado "
                "el 25/11. Si ese snapshot falta, hay que comprobar si el "
                "siguiente snapshot generado recupera esas publicaciones."
            ),
        }

    def a_dict(self, segundos: float) -> dict[str, object]:
        grupos = self.clasificar_ventana()

        def pct(n: int) -> float:
            return round(100 * n / self.entries, 2) if self.entries else 0.0

        return {
            "fuente": self.clave,
            "zip": ZIPS[self.clave],
            "inspeccionado_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "duracion_inspeccion_s": round(segundos, 1),
            "ficheros_en_zip": len(self.ficheros),
            "ficheros": self.ficheros,
            "namespaces_declarados": self.namespaces,
            "total_entries": self.entries,
            "deleted_entries": self.deleted_entries,
            "expedientes_distintos_con_DOC_CN": len(self.primera_doc_cn),
            "atom_updated_min": self.updated_min,
            "atom_updated_max": self.updated_max,
            "tipos_de_anuncio_NoticeTypeCode": dict(self.tipos_anuncio.most_common()),
            "estados_ContractFolderStatusCode": dict(self.estados.most_common()),
            "cobertura_de_campos": {
                k: {"entries": v, "pct": pct(v)}
                for k, v in sorted(self.cobertura.items(), key=lambda x: -x[1])
            },
            "unidades_de_duracion": dict(self.unidades_duracion.most_common()),
            "cpv_top30": dict(self.cpv.most_common(30)),
            "cpv_por_division": dict(self.cpv_div.most_common()),
            "analisis_huecos_publicacion_inicial": self.analisis_huecos(),
            "analisis_generacion_diaria": self.analisis_generacion(),
            "clasificacion_ventana": {k: len(v) for k, v in grupos.items()},
            "muestras_guardadas": sorted(self.muestras_guardadas),
        }, grupos


def _escribir_csv(path: Path, filas: list[dict[str, object]]) -> None:
    if not filas:
        return
    campos: list[str] = []
    for fila in filas:
        for k in fila:
            if k not in campos:
                campos.append(k)
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        for fila in filas:
            w.writerow(
                {
                    k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
                    for k, v in fila.items()
                }
            )


def inspeccionar(clave: str, max_files: int | None) -> dict[str, object]:
    zip_path = RAW_DIR / ZIPS[clave]
    if not zip_path.exists():
        raise FileNotFoundError(f"No existe {zip_path}. Ejecuta src/fetch_sources.py primero.")

    acc = Acumulador(clave)
    inicio = time.time()

    with zipfile.ZipFile(zip_path) as zf:
        nombres = sorted(zf.namelist())
        if max_files:
            nombres = nombres[:max_files]
        for i, nombre in enumerate(nombres, 1):
            info = zf.getinfo(nombre)
            antes = acc.entries
            with zf.open(nombre) as fh:
                raiz: ET.Element | None = None
                for evento, dato in ET.iterparse(fh, events=("start-ns", "start", "end")):
                    if evento == "start-ns":
                        acc.anotar_ns(dato[0], dato[1])
                    elif evento == "start":
                        if raiz is None:
                            raiz = dato
                    elif dato.tag == f"{{{ATOM}}}entry":
                        acc.procesar_entry(dato, nombre)
                        dato.clear()
                        if raiz is not None:
                            raiz.clear()
                    elif dato.tag == f"{{{AT}}}deleted-entry":
                        acc.deleted_entries += 1
                        dato.clear()
                        if raiz is not None:
                            raiz.clear()
            acc.ficheros.append(
                {
                    "nombre": nombre,
                    "bytes_comprimido": info.compress_size,
                    "bytes_original": info.file_size,
                    "fecha_en_zip": "%04d-%02d-%02dT%02d:%02d:%02d" % info.date_time,
                    "entries": acc.entries - antes,
                }
            )
            print(
                f"[{clave}] {i}/{len(nombres)} {nombre} "
                f"(+{acc.entries - antes}, total {acc.entries})",
                flush=True,
            )

    resultado, grupos = acc.a_dict(time.time() - inicio)

    (EVIDENCE_DIR / f"fuente_{clave}_inspect.json").write_text(
        json.dumps(resultado, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    for nombre_grupo, filas in grupos.items():
        _escribir_csv(EVIDENCE_DIR / f"fuente_{clave}_{nombre_grupo}.csv", filas)
        if filas:
            print(f"[{clave}] {nombre_grupo}: {len(filas)} expedientes")

    return resultado


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", choices=sorted(ZIPS))
    ap.add_argument("--max-files", type=int, default=None, help="limitar ficheros del ZIP")
    args = ap.parse_args()

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)

    claves = (
        [args.only]
        if args.only
        else [k for k in sorted(ZIPS) if (RAW_DIR / ZIPS[k]).exists()]
    )
    if not claves:
        print("No hay ZIP en data/raw/. Ejecuta src/fetch_sources.py.", file=sys.stderr)
        return 1

    for clave in claves:
        r = inspeccionar(clave, args.max_files)
        huecos = r["analisis_huecos_publicacion_inicial"]
        gen = r["analisis_generacion_diaria"]
        cls = r["clasificacion_ventana"]
        assert isinstance(huecos, dict) and isinstance(gen, dict) and isinstance(cls, dict)
        print(f"\n=== fuente {clave} ===")
        print(f"  entries                      : {r['total_entries']} ({r['deleted_entries']} tombstones)")
        print(f"  expedientes con DOC_CN       : {r['expedientes_distintos_con_DOC_CN']}")
        print(f"  atom:updated                 : {r['atom_updated_min']} .. {r['atom_updated_max']}")
        print(f"  1a publicacion = {DIA_OBJETIVO}   : {huecos.get('conteo_dia_objetivo')}")
        print(f"  1a publicacion en ventana    : {huecos.get('conteo_ventana')}")
        print(f"  mediana dias laborables      : {huecos.get('mediana_dias_laborables')}")
        print(f"  diagnostico huecos           : {huecos.get('diagnostico')}")
        print(f"  dias lab. SIN generacion     : {gen.get('dias_laborables_SIN_generacion')}")
        print(f"  clasificacion de la ventana  : {cls}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
