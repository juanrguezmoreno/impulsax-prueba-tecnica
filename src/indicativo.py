"""Cifra INDICATIVA de Fase 1: volumen de candidatos del 24/11/2026.

ATENCION: esto NO es el resultado de la prueba. Es una medida del orden de
magnitud, para dimensionar la Fase 2 y validar que los criterios de
`src/criterios.py` discriminan algo util.

Falta el paso decisivo: la verificacion de cada candidato en su fuente oficial,
que es la que confirma la fecha de publicacion inicial y completa los importes
ausentes. Por eso la lista definitiva sera MAS CORTA que la que sale de aqui:
entre los candidatos hay falsos positivos de ambito ya identificados
(p. ej. PAS 05 - 2026, que entra por CPV division 73 pero su objeto es
asistencia tecnica en sostenibilidad urbana).

Requiere haber ejecutado antes src/fetch_sources.py y src/inspect_sources.py.

Uso:
    python src/indicativo.py
"""
import csv, json, sys
sys.path.insert(0, "src")
import criterios

filas = []
for fuente in ("643", "1044"):
    p = f"research/evidence/fuente_{fuente}_publicacion_inicial_dia_objetivo.csv"
    filas += list(csv.DictReader(open(p, encoding="utf-8-sig")))

print(f"filas brutas (ambas fuentes, 1a publicacion = 24/11/2026): {len(filas)}")

def num(s):
    return float(s) if s not in ("", None) else None

# Deduplicacion entre fuentes: mismo expediente y mismo organo.
unicos = {}
dups = 0
for f in filas:
    k = ((f["expediente"] or "").strip().upper(), (f["organo"] or "").strip().upper())
    if k in unicos:
        dups += 1
        # se conserva la de 643, que trae CODICE mas completo
        if unicos[k]["fuente"] != "643":
            unicos[k] = f
    else:
        unicos[k] = f
print(f"duplicados entre fuentes: {dups}")
print(f"expedientes unicos: {len(unicos)}")

resultado = []
for f in unicos.values():
    cpvs = json.loads(f["cpv"]) if f["cpv"] else []
    motivos = criterios.motivos_ambito(cpvs, f["titulo"], f["objeto"], f["descripcion"])
    if not motivos:
        continue
    sin_iva, con_iva, est = num(f["importe_sin_iva"]), num(f["importe_con_iva"]), num(f["valor_estimado"])
    clase, motivo_imp = criterios.clasificar_importe(sin_iva, con_iva, est)
    resultado.append({
        "clase_importe": clase,
        "fuente": f["fuente"],
        "expediente": f["expediente"],
        "organo": f["organo"],
        "titulo": f["titulo"],
        "objeto": f["objeto"],
        "cpv": ",".join(cpvs),
        "importe_sin_iva": sin_iva,
        "importe_con_iva": con_iva,
        "valor_estimado": est,
        "limite_presentacion": f["limite_presentacion"],
        "tiene_pcap": f["tiene_pcap"],
        "tiene_ppt": f["tiene_ppt"],
        "num_lotes": f["num_lotes"],
        "motivo_ambito": " | ".join(motivos),
        "motivo_importe": motivo_imp,
        "enlace": f["enlace"],
    })

from collections import Counter
print(f"\nen ambito tecnologico: {len(resultado)}")
print("por clase de importe:", dict(Counter(r["clase_importe"] for r in resultado)))
print("por fuente:", dict(Counter(r["fuente"] for r in resultado)))
inc = [r for r in resultado if r["clase_importe"] == "incluido"]
fro = [r for r in resultado if r["clase_importe"] == "frontera"]
print(f"\ncon PCAP: {sum(1 for r in inc+fro if r['tiene_pcap']=='True')}/{len(inc+fro)}")
print(f"con PPT : {sum(1 for r in inc+fro if r['tiene_ppt']=='True')}/{len(inc+fro)}")

campos = list(resultado[0].keys())
with open("research/evidence/indicativo_ambito_24112026.csv", "w", newline="", encoding="utf-8-sig") as fh:
    w = csv.DictWriter(fh, fieldnames=campos)
    w.writeheader()
    for r in sorted(resultado, key=lambda r: (r["clase_importe"], -(r["importe_sin_iva"] or 0))):
        w.writerow(r)
print("\n-> research/evidence/indicativo_ambito_24112026.csv")

print("\n--- muestra: 10 incluidos ---")
for r in sorted(inc, key=lambda r: -(r["importe_sin_iva"] or 0))[:10]:
    print(f"  {r['fuente']:4s} {r['importe_sin_iva']:>10.2f} | {(r['expediente'] or '?')[:16]:16s} | {(r['titulo'] or '')[:62]}")
print("\n--- muestra: 6 frontera ---")
for r in fro[:6]:
    print(f"  {r['fuente']:4s} {str(r['importe_sin_iva']):>10s} | {(r['expediente'] or '?')[:16]:16s} | {r['motivo_importe'][:80]}")
