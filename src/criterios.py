"""Criterios de ámbito tecnológico e importe. Fase 1: solo para cifras indicativas.

Se aísla aquí para que la Fase 2 lo reutilice y para que el criterio quede
auditable en un único sitio. Cada expediente conserva el motivo por el que
entra o sale.
"""

from __future__ import annotations

import re

# Divisiones CPV del ámbito pedido (desarrollo web, software e IA).
#   48 - Paquetes de software y sistemas de información
#   72 - Servicios de TI: consultoría, desarrollo de software, Internet y apoyo
#   73 - Servicios de investigación y desarrollo (I+D en IA)
CPV_DIVISIONES = ("48", "72", "73")

# CPV concretos especialmente relevantes, para poder justificar la inclusión.
CPV_DESTACADOS = {
    "72413000": "diseno de sitios web",
    "72212224": "desarrollo de software de edicion de paginas web",
    "72212218": "desarrollo de software de gestion de licencias",
    "72262000": "servicios de desarrollo de software",
    "72267000": "mantenimiento y reparacion de software",
    "72500000": "servicios informaticos",
    "72590000": "servicios profesionales relacionados con la informatica",
    "48000000": "paquetes de software y sistemas de informacion",
    "73000000": "servicios de investigacion y desarrollo",
}

# El apostrofo catalan (l'aplicacio) se trata como separador, no como parte
# de la palabra, asi que las claves se escriben sin el.
# Cobertura razonada en castellano y en las tres lenguas cooficiales con mas
# peso en la contratacion autonomica (catalan/valenciano, gallego, euskera), ya
# que los organos de esas comunidades publican habitualmente en su lengua
# propia. No es exhaustiva: un fallo aqui no descarta nada en silencio, solo
# evita que ese expediente entre en el cribado automatico amplio (ver
# motivos_ambito) y hay que confiar en el CPV o en la revision manual.
KEYWORDS = re.compile(
    r"intelig\w*\s+artificial|intel\W?lig[eè]nci\w*\s+artificial|"  # es / ca
    r"intelixenci\w*\s+artificial|adimen\s+artifizial\w*|"  # gl / eu
    r"\bi\.?a\.?\b|\bai\b|machine\s+learning|"
    r"aprendizaje\s+autom\w+|aprenentatge\s+autom\w+|"  # es / ca
    r"aprendizaxe\s+autom\w+|ikaskuntza\s+automatik\w*|"  # gl / eu
    r"deep\s+learning|red\w*\s+neuronal\w*|xarxa\w*\s+neuronal\w*|"  # es / ca
    r"rede\s+neuronal\w*|sare\s+neuronal\w*|"  # gl / eu
    r"\bllm\b|modelo\s+de\s+lenguaje|chatbot|algoritm\w+|"
    r"vision\s+artificial|visi[oó]\w*\s+artificial|ikusmen\s+artifizial\w*|"
    r"\bweb\b|sitio\s+web|p[aà]gina\s+web|p[aà]xina\s+web|webgune\w*|"  # es/ca / gl / eu
    r"portal\s+web|\bportal\b|"
    r"\bsoftware\b|programari\w*|informatika\w*|"  # es/en / ca / eu
    r"aplicaci[oó]\w*|aplicatiu\w*|aplicaci\w*\s+m[oó]vil|\bapp\b|"
    r"desarrollo\s+(de\s+)?(software|aplicac|web)|desenvolupament\w*|"  # es / ca
    r"desenvolvemento\w*|garapen\w*|"  # gl / eu
    r"program\w+\s+inform[aà]tic\w+|inform[aà]tic\w+|"
    r"digitalizaci[oó]\w*|digitalitzaci[oó]\w*|digitalizazio\w*|"  # es / ca / eu
    r"\bapi\b|\bcloud\b|n[uú]vol\s+inform[aà]tic\w*|"  # es/en / ca
    r"\berp\b|\bcrm\b|\bsaas\b|plataforma\s+digital|"
    r"seu\s+electr[oò]nica|"  # ca
    r"sede\s+electr[oó]nica|egoitza\s+elektroniko\w*|"  # es/gl / eu
    r"administraci[oó]\w*\s+electr[oó]nica|"  # es / ca (ambas en -ó)
    r"cibersegur\w+|ciberseguretat\w*|zibersegurtasun\w*",  # es / ca / eu
    re.IGNORECASE,
)

UMBRAL_EUR = 70_000.0
# Zona en la que un error de interpretacion del importe cambia el resultado.
FRONTERA_INFERIOR_EUR = 65_000.0


def motivos_ambito(cpvs: list[str], *textos: str | None) -> list[str]:
    """Devuelve los motivos por los que el expediente es del ámbito pedido."""
    motivos: list[str] = []
    for c in cpvs:
        if c in CPV_DESTACADOS:
            motivos.append(f"CPV {c} ({CPV_DESTACADOS[c]})")
        elif c[:2] in CPV_DIVISIONES:
            motivos.append(f"CPV division {c[:2]} ({c})")
    texto = " ".join(t for t in textos if t)
    vistas: list[str] = []
    for m in KEYWORDS.finditer(texto):
        palabra = m.group(0).lower()
        if palabra not in vistas:
            vistas.append(palabra)
    if vistas:
        motivos.append("keywords: " + ", ".join(vistas[:6]))
    return motivos


def clasificar_importe(
    sin_iva: float | None, con_iva: float | None, estimado: float | None
) -> tuple[str, str]:
    """Clasifica por importe. Devuelve (clase, motivo).

    Un importe ausente es None y NUNCA se trata como 0.
    """
    presentes = {
        "sin_iva": sin_iva,
        "con_iva": con_iva,
        "valor_estimado": estimado,
    }
    bajos = [k for k, v in presentes.items() if v is not None and v < UMBRAL_EUR]

    if sin_iva is None:
        if bajos:
            return "frontera", (
                "sin presupuesto base sin IVA en el XML; por debajo del umbral "
                f"segun {', '.join(bajos)}: requiere comprobacion en fuente oficial"
            )
        return "frontera", (
            "sin presupuesto base sin IVA en el XML y ningun otro importe por "
            "debajo del umbral: requiere comprobacion en fuente oficial"
        )

    if sin_iva >= UMBRAL_EUR:
        if bajos:
            return "frontera", (
                f"presupuesto base sin IVA {sin_iva:.2f} >= {UMBRAL_EUR:.0f} pero "
                f"por debajo del umbral segun {', '.join(bajos)}"
            )
        return "excluido", f"presupuesto base sin IVA {sin_iva:.2f} >= {UMBRAL_EUR:.0f}"

    if sin_iva >= FRONTERA_INFERIOR_EUR:
        return "frontera", (
            f"presupuesto base sin IVA {sin_iva:.2f} dentro de la franja "
            f"{FRONTERA_INFERIOR_EUR:.0f}-{UMBRAL_EUR:.0f}: revisar en el PCAP"
        )

    return "incluido", f"presupuesto base sin IVA {sin_iva:.2f} < {UMBRAL_EUR:.0f}"
