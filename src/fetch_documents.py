"""Fase 3 — Descarga de los pliegos (PCAP, PPT y anexos) de los candidatos.

Descarga a `data/documents/<fuente>_<expediente saneado>/` los documentos
referenciados en el XML (`cac:LegalDocumentReference` = PCAP,
`cac:TechnicalDocumentReference` = PPT, `cac:AdditionalDocumentReference` =
anexos) de los expedientes que llegaron a licitaciones/frontera/pendientes.

Igual que en la Fase 1 se usa `curl` con User-Agent de navegador: el WAF de
PLACSP corta las peticiones con el User-Agent por defecto, y la URI del
servlet lleva `/` y `+` sin codificar, así que debe pasarse tal cual viene en
el XML (ver research/evidence/documentos_pcap_ppt.json).

Verificación por documento: código HTTP, Content-Type, bytes, SHA-256 propio y
cotejo con `cbc:DocumentHash` cuando la fuente lo publica (solo la 643).

Uso:
    python src/fetch_documents.py              # descarga lo que falte
    python src/fetch_documents.py --force      # vuelve a descargar todo
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT / "data" / "processed"
DOCS_DIR = ROOT / "data" / "documents"
EVIDENCE_DIR = ROOT / "research" / "evidence"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)
# El servlet de PLACSP tarda ~3,6 s por PDF: se espacian las peticiones.
ESPERA_SEGUNDOS = 1.0


def sanear(nombre: str) -> str:
    """Convierte un nº de expediente en un nombre de carpeta seguro."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", nombre).strip("_")[:80]


def sha256_fichero(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for bloque in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def sha1_base64(path: Path) -> str:
    """DocumentHash de PLACSP: SHA-1 en base64 (formato observado en el XML)."""
    h = hashlib.sha1()
    with path.open("rb") as fh:
        for bloque in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(bloque)
    return base64.b64encode(h.digest()).decode()


def expedientes_objetivo() -> list[dict]:
    """Los expedientes del día objetivo que llegaron a un CSV de resultado."""
    with (PROCESSED_DIR / "candidates.json").open(encoding="utf-8") as fh:
        candidatos = json.load(fh)["candidatos"]
    por_clave = {(c["fuente"], c.get("expediente")): c for c in candidatos}

    objetivo: list[dict] = []
    for grupo in ("licitaciones", "frontera", "pendientes"):
        ruta = PROCESSED_DIR / f"{grupo}.csv"
        with ruta.open(encoding="utf-8-sig") as fh:
            for fila in csv.DictReader(fh):
                if fila["en_dia_objetivo"] != "True":
                    continue
                dossier = por_clave.get((fila["fuente"], fila["expediente"]))
                if dossier is None:
                    print(f"  AVISO: {fila['expediente']} no esta en candidates.json")
                    continue
                objetivo.append({"grupo": grupo, "dossier": dossier})
    return objetivo


def descargar(url: str, destino: Path) -> dict[str, object]:
    curl = shutil.which("curl") or shutil.which("curl.exe")
    if not curl:
        raise RuntimeError("curl no esta disponible en PATH")
    formato = (
        '{"http_code":%{http_code},"size_download":%{size_download},'
        '"content_type":"%{content_type}","time_total":%{time_total}}'
    )
    cmd = [
        curl, "-sS", "-L",
        "--retry", "2", "--retry-delay", "3",
        "--max-time", "180", "--connect-timeout", "30",
        "-A", USER_AGENT,
        "-o", str(destino),
        "-w", formato,
        url,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    info: dict[str, object] = {"curl_exit": proc.returncode}
    if proc.stderr.strip():
        info["curl_stderr"] = proc.stderr.strip()[:500]
    try:
        info.update(json.loads(proc.stdout.strip() or "{}"))
    except json.JSONDecodeError:
        info["curl_write_out"] = proc.stdout.strip()[:300]
    return info


def procesar_documento(
    doc: dict, tipo: str, carpeta: Path, indice: int, force: bool
) -> dict[str, object]:
    uri = doc.get("uri")
    registro: dict[str, object] = {
        "tipo": tipo,
        "id_en_xml": doc.get("id"),
        "uri": uri,
        "document_hash_xml": doc.get("hash"),
    }
    if not uri:
        registro["resultado"] = "SIN URI en el XML"
        return registro

    # El nombre del fichero local sale del id del XML cuando es util.
    base = sanear(doc.get("id") or f"{tipo}_{indice}")
    if not base.lower().endswith(".pdf"):
        base += ".pdf"
    destino = carpeta / f"{tipo}_{indice:02d}_{base}"
    registro["fichero_local"] = str(destino.relative_to(ROOT))

    if destino.exists() and not force:
        registro["resultado"] = "YA DESCARGADO"
    else:
        carpeta.mkdir(parents=True, exist_ok=True)
        registro.update(descargar(uri, destino))
        time.sleep(ESPERA_SEGUNDOS)
        if registro.get("curl_exit") != 0 or not destino.exists():
            registro["resultado"] = "FALLO"
            return registro
        registro["resultado"] = "OK"

    if destino.exists():
        registro["bytes"] = destino.stat().st_size
        with destino.open("rb") as fh:
            cabecera = fh.read(5)
        registro["es_pdf"] = cabecera.startswith(b"%PDF")
        registro["sha256"] = sha256_fichero(destino)
        if doc.get("hash"):
            calculado = sha1_base64(destino)
            registro["sha1_base64_calculado"] = calculado
            registro["document_hash_coincide"] = calculado == doc["hash"]
    return registro


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    objetivo = expedientes_objetivo()
    print(f"Expedientes objetivo: {len(objetivo)}")

    evidencia: list[dict[str, object]] = []
    for item in objetivo:
        d = item["dossier"]
        carpeta = DOCS_DIR / f"{d['fuente']}_{sanear(d['expediente'])}"
        docs: list[dict[str, object]] = []
        for tipo, clave in (("PCAP", "pcap"), ("PPT", "ppt"), ("ANEXO", "anexos")):
            for i, doc in enumerate(d.get(clave) or [], 1):
                docs.append(procesar_documento(doc, tipo, carpeta, i, args.force))

        entrada = {
            "grupo": item["grupo"],
            "fuente": d["fuente"],
            "expediente": d["expediente"],
            "organo": d["organo"],
            "titulo": d["titulo"],
            "enlace_oficial": d["enlace"],
            "carpeta": str(carpeta.relative_to(ROOT)),
            "documentos": docs,
        }
        evidencia.append(entrada)
        ok = sum(1 for x in docs if x.get("resultado") in ("OK", "YA DESCARGADO"))
        print(f"  [{d['fuente']}] {d['expediente']:<26} {ok}/{len(docs)} documentos")

    salida = EVIDENCE_DIR / "documentos_descargados.json"
    with salida.open("w", encoding="utf-8") as fh:
        json.dump(
            {
                "descargado_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "expedientes": evidencia,
            },
            fh,
            indent=2,
            ensure_ascii=False,
        )
    print(f"\nEvidencia -> {salida.relative_to(ROOT)}")

    total = sum(len(e["documentos"]) for e in evidencia)
    fallos = sum(
        1 for e in evidencia for x in e["documentos"] if x.get("resultado") not in ("OK", "YA DESCARGADO")
    )
    hash_malo = sum(
        1
        for e in evidencia
        for x in e["documentos"]
        if x.get("document_hash_coincide") is False
    )
    no_pdf = sum(
        1 for e in evidencia for x in e["documentos"] if x.get("es_pdf") is False
    )
    print(f"Total documentos: {total} | fallos: {fallos} | hash no coincide: {hash_malo} | no PDF: {no_pdf}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
