"""Script temporal de apoyo (solo lectura) para la Fase 3 - busqueda complementaria.
No forma parte del pipeline. Busca un ContractFolderID en los ZIP crudos de
data/raw/ y muestra sus bloques ValidNoticeInfo (NoticeTypeCode, IssueDate) y
el organo. Reutiliza las mismas rutas XML que src/pipeline.py.
Uso: .venv/Scripts/python.exe research/evidence/_lookup_expediente.py <expediente>
"""
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))
from inspect_sources import ATOM, CAC, CACP, CBC, CBCP, RAW_DIR, ZIPS, texto  # noqa: E402


def buscar(expediente):
    encontrados = []
    for fuente, zip_name in ZIPS.items():
        zip_path = RAW_DIR / zip_name
        if not zip_path.exists():
            continue
        with zipfile.ZipFile(zip_path) as zf:
            for name in sorted(zf.namelist()):
                if not name.endswith(".atom"):
                    continue
                with zf.open(name) as f:
                    try:
                        for _, elem in ET.iterparse(f, events=("end",)):
                            if elem.tag != f"{{{ATOM}}}entry":
                                continue
                            cfs = elem.find(f"{{{CACP}}}ContractFolderStatus")
                            if cfs is None:
                                elem.clear()
                                continue
                            cfid = texto(cfs.find(f"{{{CBC}}}ContractFolderID"))
                            if cfid == expediente:
                                party_located = cfs.find(f".//{{{CACP}}}LocatedContractingParty")
                                party = party_located.find(f"{{{CAC}}}Party") if party_located is not None else None
                                organo = texto(party.find(f"{{{CAC}}}PartyName/{{{CBC}}}Name")) if party is not None else None
                                notices = []
                                for vni in cfs.findall(f"{{{CACP}}}ValidNoticeInfo"):
                                    tipo = texto(vni.find(f"{{{CBCP}}}NoticeTypeCode")) or "(sin_tipo)"
                                    for issue in vni.iter(f"{{{CBC}}}IssueDate"):
                                        fecha = texto(issue)
                                        if fecha:
                                            notices.append({"tipo": tipo, "fecha": fecha})
                                titulo = texto(elem.find(f"{{{ATOM}}}title"))
                                encontrados.append({
                                    "fuente": fuente,
                                    "fichero_zip": name,
                                    "organo": organo,
                                    "titulo": titulo,
                                    "valid_notice_info": notices,
                                })
                            elem.clear()
                    except ET.ParseError:
                        pass
    return encontrados


if __name__ == "__main__":
    import json
    exp = sys.argv[1]
    print(json.dumps(buscar(exp), indent=2, ensure_ascii=False))
