"""Descarga y verifica los ZIP oficiales de sindicación de la PLACSP.

Fase 1 de la prueba técnica: comprobar la disponibilidad REAL de las fuentes y
conservar la evidencia de cada comprobación. No transforma ni filtra datos.

Por qué curl y no urllib/requests: el servidor oficial está detrás de un WAF que
corta las peticiones HEAD (connection reset) y que hizo fallar a
Invoke-WebRequest con "Error inesperado de recepción". curl con un User-Agent de
navegador es el único cliente que respondió de forma fiable en las pruebas.
Además la respuesta es `Transfer-Encoding: chunked` sin `Accept-Ranges`, por lo
que no hay descarga reanudable: si se corta, se reinicia.

Uso:
    python src/fetch_sources.py                 # descarga lo que falte y verifica
    python src/fetch_sources.py --only 1044     # solo una fuente
    python src/fetch_sources.py --verify-only    # no descarga, revalida lo que hay
    python src/fetch_sources.py --force          # vuelve a descargar aunque exista
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
EVIDENCE_DIR = ROOT / "research" / "evidence"

# User-Agent de navegador: con el UA por defecto de curl el WAF corta la conexión.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)

BASE = "https://contrataciondelsectorpublico.gob.es/sindicacion"

SOURCES: dict[str, dict[str, str]] = {
    "643": {
        "nombre": "Licitaciones perfiles del contratante (completo v3)",
        "url": f"{BASE}/sindicacion_643/licitacionesPerfilesContratanteCompleto3_202611.zip",
        "atom": f"{BASE}/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom",
        "fichero": "licitacionesPerfilesContratanteCompleto3_202611.zip",
    },
    "1044": {
        "nombre": "Plataformas agregadas sin menores",
        "url": f"{BASE}/sindicacion_1044/PlataformasAgregadasSinMenores_202611.zip",
        "atom": f"{BASE}/sindicacion_1044/PlataformasAgregadasSinMenores.atom",
        "fichero": "PlataformasAgregadasSinMenores_202611.zip",
    },
}


def ahora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_fichero(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for bloque in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def parsear_cabeceras(texto: str) -> list[dict[str, object]]:
    """Separa los bloques de cabeceras de curl (-L puede producir varios)."""
    bloques: list[dict[str, object]] = []
    actual: dict[str, object] | None = None
    for linea in texto.splitlines():
        linea = linea.rstrip("\r")
        if linea.startswith("HTTP/"):
            actual = {"status_line": linea, "headers": {}}
            bloques.append(actual)
        elif linea and actual is not None and ":" in linea:
            clave, _, valor = linea.partition(":")
            headers = actual["headers"]
            assert isinstance(headers, dict)
            # Set-Cookie aparece repetido; se acumula en lista.
            clave = clave.strip()
            valor = valor.strip()
            if clave in headers:
                previo = headers[clave]
                headers[clave] = (previo if isinstance(previo, list) else [previo]) + [valor]
            else:
                headers[clave] = valor
    return bloques


def descargar(clave: str, destino: Path, cabeceras_path: Path) -> dict[str, object]:
    """Descarga con curl y devuelve las métricas de la transferencia."""
    curl = shutil.which("curl") or shutil.which("curl.exe")
    if not curl:
        raise RuntimeError("curl no está disponible en PATH")

    url = SOURCES[clave]["url"]
    parcial = destino.with_suffix(destino.suffix + ".part")
    formato = (
        '{"http_code":%{http_code},"size_download":%{size_download},'
        '"content_type":"%{content_type}","time_total":%{time_total},'
        '"speed_download":%{speed_download},"url_effective":"%{url_effective}",'
        '"num_redirects":%{num_redirects}}'
    )
    cmd = [
        curl,
        "-sS",
        "-L",
        "--retry", "3",
        "--retry-delay", "5",
        "--retry-all-errors",
        "--max-time", "3600",
        "--connect-timeout", "30",
        "-A", USER_AGENT,
        "-D", str(cabeceras_path),
        "-o", str(parcial),
        "-w", formato,
        url,
    ]
    inicio = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    duracion = time.time() - inicio

    metricas: dict[str, object] = {
        "curl_exit_code": proc.returncode,
        "curl_stderr": proc.stderr.strip()[:2000],
        "duracion_s": round(duracion, 1),
    }
    try:
        metricas.update(json.loads(proc.stdout.strip() or "{}"))
    except json.JSONDecodeError:
        metricas["curl_write_out_raw"] = proc.stdout.strip()[:2000]

    if proc.returncode != 0:
        # No se renombra el .part: un ZIP truncado no debe parecer completo.
        metricas["resultado"] = "FALLO"
        return metricas

    parcial.replace(destino)
    metricas["resultado"] = "OK"
    return metricas


def verificar_zip(path: Path) -> dict[str, object]:
    """Comprobaciones reales de integridad, no solo 'pesa mucho'."""
    info: dict[str, object] = {"ruta": str(path.relative_to(ROOT))}
    if not path.exists():
        info["existe"] = False
        return info

    info["existe"] = True
    info["tamano_bytes"] = path.stat().st_size

    with path.open("rb") as fh:
        firma = fh.read(4)
    info["firma_hex"] = firma.hex()
    info["firma_pk_valida"] = firma == b"PK\x03\x04"

    info["is_zipfile"] = zipfile.is_zipfile(path)
    if not info["is_zipfile"]:
        info["zip_valido"] = False
        return info

    with zipfile.ZipFile(path) as zf:
        nombres = zf.namelist()
        corrupto = zf.testzip()  # None si todos los CRC son correctos
        total_sin_comprimir = sum(i.file_size for i in zf.infolist())
        extensiones: dict[str, int] = {}
        for n in nombres:
            ext = Path(n).suffix.lower() or "(sin extension)"
            extensiones[ext] = extensiones.get(ext, 0) + 1

    info["num_ficheros"] = len(nombres)
    info["primer_crc_corrupto"] = corrupto
    info["zip_valido"] = corrupto is None
    info["tamano_descomprimido_bytes"] = total_sin_comprimir
    info["ratio_compresion"] = (
        round(total_sin_comprimir / info["tamano_bytes"], 2) if info["tamano_bytes"] else None
    )
    info["extensiones"] = extensiones
    info["muestra_nombres"] = nombres[:10]
    info["sha256"] = sha256_fichero(path)
    return info


def procesar(clave: str, *, verify_only: bool, force: bool) -> dict[str, object]:
    fuente = SOURCES[clave]
    destino = RAW_DIR / fuente["fichero"]
    cabeceras_path = EVIDENCE_DIR / f"fuente_{clave}_headers.txt"
    evidencia_path = EVIDENCE_DIR / f"fuente_{clave}_fetch.json"

    evidencia: dict[str, object] = {
        "fuente": clave,
        "nombre": fuente["nombre"],
        "url": fuente["url"],
        "url_atom_vivo": fuente["atom"],
        "comprobado_utc": ahora_utc(),
        "cliente": "curl (subprocess)",
        "user_agent": USER_AGENT,
    }

    if verify_only:
        evidencia["descarga"] = {"resultado": "OMITIDA (--verify-only)"}
    elif destino.exists() and not force:
        evidencia["descarga"] = {"resultado": "OMITIDA (fichero ya presente)"}
    else:
        print(f"[{clave}] descargando {fuente['url']}", flush=True)
        evidencia["descarga"] = descargar(clave, destino, cabeceras_path)
        print(f"[{clave}] descarga: {evidencia['descarga'].get('resultado')}", flush=True)

    if cabeceras_path.exists():
        texto = cabeceras_path.read_text(encoding="utf-8", errors="replace")
        bloques = parsear_cabeceras(texto)
        # Las cookies del WAF son identificadores de sesión: no se conservan.
        for b in bloques:
            headers = b["headers"]
            assert isinstance(headers, dict)
            if "Set-Cookie" in headers:
                headers["Set-Cookie"] = "(omitido: cookie de sesion del WAF)"
        evidencia["respuesta_http"] = bloques

    print(f"[{clave}] verificando ZIP...", flush=True)
    evidencia["verificacion_zip"] = verificar_zip(destino)

    evidencia_path.write_text(
        json.dumps(evidencia, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[{clave}] evidencia -> {evidencia_path.relative_to(ROOT)}", flush=True)
    return evidencia


def resumen(evidencias: list[dict[str, object]]) -> None:
    print("\n=== RESUMEN ===")
    for e in evidencias:
        v = e.get("verificacion_zip", {})
        assert isinstance(v, dict)
        http = "-"
        respuesta = e.get("respuesta_http")
        if isinstance(respuesta, list) and respuesta:
            linea = respuesta[-1].get("status_line", "")
            m = re.search(r"\b(\d{3})\b", str(linea))
            http = m.group(1) if m else str(linea)
        print(
            f"fuente {e['fuente']}: http={http} "
            f"bytes={v.get('tamano_bytes')} "
            f"zip_valido={v.get('zip_valido')} "
            f"ficheros={v.get('num_ficheros')} "
            f"sha256={str(v.get('sha256'))[:16]}..."
        )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", choices=sorted(SOURCES), help="procesar solo esta fuente")
    ap.add_argument("--verify-only", action="store_true", help="no descargar, solo verificar")
    ap.add_argument("--force", action="store_true", help="re-descargar aunque exista")
    args = ap.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

    claves = [args.only] if args.only else sorted(SOURCES)
    evidencias = [
        procesar(c, verify_only=args.verify_only, force=args.force) for c in claves
    ]
    resumen(evidencias)

    fallos = [
        e
        for e in evidencias
        if not (e.get("verificacion_zip") or {}).get("zip_valido")  # type: ignore[union-attr]
    ]
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
