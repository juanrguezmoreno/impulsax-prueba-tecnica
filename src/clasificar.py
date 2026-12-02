"""Fase 2, paso final — clasificación en licitaciones/frontera/excluidos/pendientes.

Entrada: `data/processed/candidates.json` (dossier amplio, Fase 2 paso 1-7) +
`src/revision_manual.py` (revisión individual de los candidatos tecnológicos
del día objetivo, paso 8) + `research/evidence/verificacion_oficial_fase2.json`
(contraste con fuente oficial, paso 9).

Reglas de clasificación (documentadas también en `research/validation.md`):

1. Solo los expedientes con primera publicación EXACTA el 24/11/2026
   (`en_dia_objetivo`) entran en la clasificación final de
   licitaciones/frontera/excluidos. Los de la ventana de contexto (23 o 25/11)
   van a `pendientes.csv` como contexto, sin forzar su inclusión en el
   resultado (decisión acordada: "resultado oficial = 24/11 exacto").

2. Para los del día objetivo:
   - Si tienen señal automática de ámbito (CPV/keyword) pero NO se revisaron
     individualmente (no debería ocurrir: los 36 con señal están en
     `revision_manual.REVISION`) -> pendientes, por seguridad.
   - `ambito_confirmado is False` (revisado y descartado) -> excluidos.
   - Sin señal automática de ambito -> excluidos (título/objeto están
     presentes en ~100% de los casos; la ausencia de señal es una decisión
     defendible, no un descarte de datos incompletos).
   - `ambito_confirmado` True o None, pero `importe_clase == "excluido"`
     -> excluidos (el importe ya descarta, sea cual sea el ámbito).
   - `ambito_confirmado is None` (dudoso) -> pendientes.
   - `ambito_confirmado is True` y `importe_clase == "incluido"`:
       - con lotes -> frontera (instrucción explícita: separar los lotes).
       - sin lotes -> licitaciones (resultado final).
   - `ambito_confirmado is True` y `importe_clase == "frontera"` -> frontera.

3. Las correcciones de importe documentadas en `revision_manual.py`
   (`correccion_importe`, hallazgo del expediente gallego) se aplican antes
   de evaluar las reglas anteriores.

Uso:
    python src/clasificar.py
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import revision_manual  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT / "data" / "processed"
CANDIDATES_PATH = PROCESSED_DIR / "candidates.json"


def cargar_candidatos() -> list[dict]:
    with CANDIDATES_PATH.open(encoding="utf-8") as fh:
        data = json.load(fh)
    return data["candidatos"]


def aplicar_revision(dossier: dict) -> dict:
    """Añade al dossier los campos de la revisión manual (si existe)."""
    k = revision_manual.clave(dossier)
    rev = revision_manual.REVISION.get(k)
    dossier["revisado_individualmente"] = rev is not None
    dossier["ambito_confirmado"] = rev["ambito_confirmado"] if rev else None
    dossier["motivo_revision_manual"] = rev["motivo"] if rev else None
    dossier["verificado_oficialmente"] = bool(rev and rev.get("verificado_oficialmente"))
    if rev and rev.get("documentos_obtenidos_manualmente"):
        # El indicador de disponibilidad (tiene_pcap/tiene_ppt) se calcula a
        # partir de las referencias del XML (LegalDocumentReference /
        # TechnicalDocumentReference); si el documento se obtuvo por otra vía
        # (p.ej. descarga manual tras el bloqueo de un reCAPTCHA) el indicador
        # quedaría en falso aun teniendo el pliego ya analizado. Se corrige
        # explícitamente aquí, documentando el motivo.
        doc = rev["documentos_obtenidos_manualmente"]
        if doc.get("pcap"):
            dossier["pcap"] = (dossier.get("pcap") or []) + ["(obtenido manualmente, ver nota del pliego)"]
        if doc.get("ppt"):
            dossier["ppt"] = (dossier.get("ppt") or []) + ["(obtenido manualmente, ver nota del pliego)"]
        dossier["documentos_obtenidos_manualmente_motivo"] = doc.get("motivo")

    if rev and rev.get("forzar_revision"):
        # Hallazgo manual sin señal automática de CPV/keyword (p.ej. el
        # contenido relevante solo aparece en el PPT, no en el XML): se
        # fuerza a que decidir_bucket() lo evalúe igual que si tuviera señal.
        dossier["tiene_senal_ambito"] = True
        motivo_forzado = "forzado tras revisión manual del PCAP/PPT (sin señal CPV/keyword en el XML)"
        motivos = list(dict.fromkeys(dossier.get("ambito_motivos_automaticos") or []))
        # Idempotente: candidates.json se reescribe en cada ejecución y
        # re-leerlo no debe acumular el mismo motivo una y otra vez.
        if motivo_forzado not in motivos:
            motivos.append(motivo_forzado)
        dossier["ambito_motivos_automaticos"] = motivos
        dossier["revisado_individualmente"] = True

    if rev and rev.get("correccion_importe"):
        corr = rev["correccion_importe"]
        dossier["importe_sin_iva_original_xml"] = dossier["importe_sin_iva"]
        dossier["importe_con_iva_original_xml"] = dossier["importe_con_iva"]
        dossier["importe_sin_iva"] = corr["importe_sin_iva"]
        dossier["importe_con_iva"] = corr["importe_con_iva"]
        dossier["valor_estimado"] = corr["valor_estimado"]
        dossier["correccion_importe_motivo"] = corr["motivo"]
        # Reclasificar con los importes corregidos (reutiliza criterios.py).
        import criterios

        clase, motivo_importe = criterios.clasificar_importe(
            dossier["importe_sin_iva"], dossier["importe_con_iva"], dossier["valor_estimado"]
        )
        dossier["importe_clase"] = clase
        dossier["importe_motivo"] = motivo_importe
    return dossier


def decidir_bucket(d: dict) -> tuple[str, str]:
    """Devuelve (bucket, motivo_final) para un expediente del día objetivo."""
    ambito = d.get("ambito_confirmado")
    tiene_senal = d.get("tiene_senal_ambito")
    importe_clase = d.get("importe_clase")
    lotes = d.get("tiene_lotes")

    # Resolución final manual de un caso fronterizo por lotes (revisión
    # post-entrega, paso 8+): anula el agrupado automático por lotes/ámbito
    # para que un expediente ya investigado deje de depender indefinidamente
    # de "frontera"/"pendientes". Ver src/revision_manual.py.
    k = revision_manual.clave(d)
    rev = revision_manual.REVISION.get(k)
    if rev and rev.get("bucket_forzado"):
        return rev["bucket_forzado"], f"resolución manual final: {d.get('motivo_revision_manual')}"

    if not tiene_senal:
        return "excluidos", (
            "sin señal automática de ámbito (ni CPV de la lista blanca ni "
            "keyword en título/objeto/lotes)"
        )

    if not d.get("revisado_individualmente"):
        return "pendientes", (
            "tiene señal de ámbito pero no fue revisado individualmente "
            "(no debería ocurrir; revisar src/revision_manual.py)"
        )

    if ambito is False:
        base = f"revisión individual: {d.get('motivo_revision_manual')}"
        if importe_clase == "excluido":
            base += f"; además, importe: {d.get('importe_motivo')}"
        return "excluidos", base

    if importe_clase == "excluido":
        return "excluidos", (
            f"ámbito confirmado pero importe: {d.get('importe_motivo')}"
        )

    if ambito is None:
        return "pendientes", f"ámbito dudoso: {d.get('motivo_revision_manual')}"

    # ambito is True de aquí en adelante
    if importe_clase == "frontera":
        return "frontera", f"ámbito confirmado; importe fronterizo: {d.get('importe_motivo')}"

    # num_lotes == 1 no es una separación real en lotes: varias plataformas
    # (p.ej. la gallega) envuelven un contrato SIN lotes en un único "lote 0"
    # artificial que reproduce el propio contrato. Verificado en PcPG/2026/829652:
    # la ficha oficial dice literalmente "Nº lotes: _" (ninguno), pese a que el
    # XML trae un bloque ProcurementProjectLot. Solo >=2 lotes es una
    # separación real que justifica enviarlo a frontera para revisión por lote.
    if lotes and d.get("num_lotes", 0) >= 2:
        return "frontera", (
            f"ámbito confirmado; importe < 70.000 € ({d.get('importe_motivo')}), "
            f"pero tiene {d.get('num_lotes')} lotes: se separa para revisión por lote "
            "(instrucción explícita de no aplicar el agregado sin más)"
        )

    return "licitaciones", (
        f"ámbito confirmado ({d.get('motivo_revision_manual')}); "
        f"importe: {d.get('importe_motivo')}"
    )


def clasificar(candidatos: list[dict]) -> dict[str, list[dict]]:
    buckets: dict[str, list[dict]] = {
        "licitaciones": [],
        "frontera": [],
        "excluidos": [],
        "pendientes": [],
    }

    for d in candidatos:
        aplicar_revision(d)

        if not d.get("en_dia_objetivo"):
            # Ventana de contexto (23 o 25/11), no el día exacto.
            if d.get("duplicado_de"):
                continue  # evita contar duplicados dos veces en el contexto
            d["ambito_confirmado"] = None
            fecha = d.get("fecha_publicacion_inicial")
            if d.get("tiene_senal_ambito"):
                # Señal automática de ámbito, pero fuera del día exacto: se
                # conserva como pendiente (posible interés si se amplía la
                # ventana), NO revisado individualmente uno a uno (alcance
                # documentado en research/validation.md), nunca forzado al
                # resultado final.
                d["motivo_final"] = (
                    f"primera publicación {fecha} (contexto 23/25-11, no el "
                    "día exacto 24/11); tiene señal automática de ámbito "
                    f"({d.get('ambito_motivos_automaticos')}) pero no se "
                    "revisó individualmente por estar fuera del día objetivo"
                )
                buckets["pendientes"].append(d)
            else:
                d["motivo_final"] = (
                    f"primera publicación {fecha} (no es el día exacto "
                    "24/11) y sin señal automática de ámbito"
                )
                buckets["excluidos"].append(d)
            continue

        if d.get("duplicado_de"):
            d["motivo_final"] = f"duplicado de {d['duplicado_de']}"
            buckets["excluidos"].append(d)
            continue

        bucket, motivo = decidir_bucket(d)
        d["motivo_final"] = motivo
        buckets[bucket].append(d)

    return buckets


# AVISO (encontrado en la auditoría de la Fase 3): (fuente, expediente) NO es
# clave única dentro de excluidos.csv ni pendientes.csv. ContractFolderID no es
# globalmente único (ver pipeline._clave_agregacion); dos expedientes de
# órganos distintos pueden compartir el mismo número simple y, si ambos caen
# fuera del resultado final, ambas filas aparecen en el mismo CSV con el
# mismo (fuente, expediente) pero "organo" distinto. No están fusionados —
# cada fila es correcta y completa — pero un consumidor que busque por
# (fuente, expediente) debe desambiguar también por "organo". No ocurre en
# licitaciones.csv ni frontera.csv (0 colisiones verificadas ahí).
CAMPOS_CSV = [
    "fuente",
    "expediente",
    "titulo",
    "organo",
    "estado",
    "fecha_publicacion_inicial",
    "en_dia_objetivo",
    "importe_sin_iva",
    "importe_con_iva",
    "valor_estimado",
    "importe_clase",
    "tiene_lotes",
    "num_lotes",
    "ambito_confirmado",
    "tiene_senal_ambito",
    "ambito_motivos_automaticos",
    "verificado_oficialmente",
    "tiene_pcap",
    "tiene_ppt",
    "enlace",
    "motivo_final",
]


def _fila_csv(d: dict) -> dict:
    fila = {}
    for campo in CAMPOS_CSV:
        if campo == "tiene_pcap":
            fila[campo] = bool(d.get("pcap"))
        elif campo == "tiene_ppt":
            fila[campo] = bool(d.get("ppt"))
        else:
            v = d.get(campo)
            fila[campo] = json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
    return fila


def escribir_csv(path: Path, filas: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=CAMPOS_CSV)
        w.writeheader()
        for d in filas:
            w.writerow(_fila_csv(d))


def main() -> int:
    candidatos = cargar_candidatos()
    buckets = clasificar(candidatos)

    for nombre, filas in buckets.items():
        escribir_csv(PROCESSED_DIR / f"{nombre}.csv", filas)

    # candidates.json se re-escribe con los campos de revisión añadidos,
    # para que quede como el dossier definitivo auditable.
    meta = {
        "generado_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "num_candidatos_totales": len(candidatos),
        "recuentos": {k: len(v) for k, v in buckets.items()},
    }
    with CANDIDATES_PATH.open("w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "candidatos": candidatos}, fh, indent=2, ensure_ascii=False)

    print("=== RECUENTO FINAL ===")
    for nombre, filas in buckets.items():
        print(f"  {nombre:14s} {len(filas)}")
    print()
    print("--- licitaciones.csv (resultado) ---")
    for d in buckets["licitaciones"]:
        print(f"  [{d['fuente']}] {d['expediente']!s:25s} {d['importe_sin_iva']!s:>12s} € {d['titulo'][:70]}")
    print()
    print("--- frontera.csv ---")
    for d in buckets["frontera"]:
        print(f"  [{d['fuente']}] {d['expediente']!s:25s} {d['importe_sin_iva']!s:>12s} € lotes={d['num_lotes']} {d['titulo'][:60]}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
