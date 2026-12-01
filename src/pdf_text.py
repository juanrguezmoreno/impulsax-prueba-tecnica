"""Utilidad de extracción de texto de los pliegos, con número de página.

Se usa para que cada dato extraído de un PCAP/PPT sea citable: toda línea
lleva su página de origen, así que el Excel final puede referenciar
"PCAP p. 12" y cualquiera puede comprobarlo.

Uso como script:
    python src/pdf_text.py data/documents/643_310_26            # volcado completo
    python src/pdf_text.py <carpeta> --buscar "baja temeraria"  # solo lo que coincide
    python src/pdf_text.py <carpeta> --paginas 3-8              # rango de paginas

Uso como modulo:
    from pdf_text import texto_por_pagina, buscar
"""

from __future__ import annotations

import argparse
import io
import re
import sys

# La consola de Windows usa cp1252 por defecto, que no cubre caracteres como
# el signo menos matematico (U+2212) que aparecen en formulas de los pliegos.
# Forzar UTF-8 en stdout evita que el volcado de texto crashee a mitad.
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def texto_por_pagina(pdf: Path) -> list[str]:
    """Devuelve el texto de cada página. Lista vacía si el PDF no es legible."""
    try:
        import pdfplumber
    except ImportError:  # pragma: no cover
        print("Falta pdfplumber: .venv/Scripts/python.exe -m pip install pdfplumber")
        raise

    paginas: list[str] = []
    with pdfplumber.open(pdf) as doc:
        for pagina in doc.pages:
            paginas.append(pagina.extract_text() or "")
    return paginas


def es_escaneado(paginas: list[str], umbral_caracteres: int = 100) -> bool:
    """Un PDF con muy poco texto extraíble es probablemente un escaneo.

    Importa marcarlo: si no hay capa de texto, los datos NO se pueden extraer
    de forma fiable y hay que decirlo en vez de inventar nada.
    """
    if not paginas:
        return True
    media = sum(len(p.strip()) for p in paginas) / len(paginas)
    return media < umbral_caracteres


def buscar(paginas: list[str], patron: str, contexto: int = 400) -> list[tuple[int, str]]:
    """Busca un patrón (regex, sin distinguir mayúsculas) y devuelve (página, extracto)."""
    rx = re.compile(patron, re.IGNORECASE)
    hallazgos: list[tuple[int, str]] = []
    for i, texto in enumerate(paginas, 1):
        for m in rx.finditer(texto):
            inicio = max(0, m.start() - contexto // 2)
            hallazgos.append((i, texto[inicio : m.end() + contexto // 2]))
    return hallazgos


def pdfs_de(carpeta: Path) -> list[Path]:
    return sorted(p for p in carpeta.glob("*.pdf"))


def _rango(spec: str) -> range:
    if "-" in spec:
        a, b = spec.split("-", 1)
        return range(int(a), int(b) + 1)
    n = int(spec)
    return range(n, n + 1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("ruta", help="carpeta de documentos o un PDF concreto")
    ap.add_argument("--buscar", help="patron regex a buscar")
    ap.add_argument("--paginas", help="rango de paginas, p.ej. 3-8")
    ap.add_argument("--contexto", type=int, default=400)
    args = ap.parse_args()

    ruta = Path(args.ruta)
    if not ruta.is_absolute():
        ruta = ROOT / ruta
    objetivos = [ruta] if ruta.suffix.lower() == ".pdf" else pdfs_de(ruta)
    if not objetivos:
        print(f"Sin PDFs en {ruta}", file=sys.stderr)
        return 1

    for pdf in objetivos:
        with pdf.open("rb") as fh:
            es_pdf_real = fh.read(5) == b"%PDF-"
        if not es_pdf_real:
            print(
                f"\n{'=' * 78}\n### {pdf.name}\n{'=' * 78}\n"
                "  [NO ES UN PDF REAL: firma de fichero distinta (p.ej. .docx/.xlsx "
                "renombrado). Omitido; ver research/evidence/documentos_descargados.json]"
            )
            continue
        try:
            paginas = texto_por_pagina(pdf)
        except Exception as e:  # pragma: no cover - PDF corrupto o cifrado
            print(f"\n{'=' * 78}\n### {pdf.name}\n{'=' * 78}\n  [ERROR AL ABRIR: {e}]")
            continue
        aviso = "  [SIN CAPA DE TEXTO: posible escaneo]" if es_escaneado(paginas) else ""
        print(f"\n{'=' * 78}\n### {pdf.name} ({len(paginas)} paginas){aviso}\n{'=' * 78}")

        if args.buscar:
            for num, extracto in buscar(paginas, args.buscar, args.contexto):
                limpio = re.sub(r"\s+", " ", extracto).strip()
                print(f"\n--- p.{num} ---\n{limpio}")
            continue

        numeros = _rango(args.paginas) if args.paginas else range(1, len(paginas) + 1)
        for num in numeros:
            if 1 <= num <= len(paginas):
                print(f"\n--- p.{num} ---\n{paginas[num - 1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
