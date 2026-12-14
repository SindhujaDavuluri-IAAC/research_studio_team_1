"""Street addresses for Catastro plots, from Catastro's INSPIRE Addresses bulk download (no live request).

    py -m surrogate.catastro_atom download     the Addresses zip (A.ES.SDGC.AD.08900.zip) next to Buildings and Parcels
    py -m surrogate.addresses                  -> data/surrogate/atom/addresses.json (plot -> label), git-ignored

Each AD:Address has a local id 08.900.<street code>.<number>.<14-character plot ref>, a street (ThoroughfareName,
"CL PALLARS") and a postcode (PostalDescriptor, "8005"). Several addresses can share one plot: the label uses the
street with the most addresses on that plot and its lowest number, plus "(+N)" for the other addresses.
Label: "Carrer de Pallars 207, 08005 (+2)".
"""
import html
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

from surrogate.catastro_atom import ATOM_DIR

ZIP = ATOM_DIR / "A.ES.SDGC.AD.08900.zip"
OUT = ATOM_DIR / "addresses.json"

# Catastro's street type codes -> the Catalan word used on Barcelona's street signs
STREET_TYPE = {"CL": "Carrer", "PJ": "Passatge", "PZ": "Plaça", "AV": "Avinguda", "PS": "Passeig", "CM": "Camí",
               "CR": "Carretera", "BJ": "Baixada", "RB": "Rambla", "TO": "Torrent", "ML": "Moll", "RD": "Ronda",
               "RR": "Riera", "JR": "Jardí", "CT": "Costa", "CJ": "Carreró", "PC": "Placeta", "TR": "Travessera",
               "GV": "Gran Via", "ES": "Escales", "PL": "Polígon", "JD": "Jardins", "VR": "Vorera", "VI": "Via",
               "PD": "Partida", "PQ": "Parc", "PU": "Pont", "LG": "Lloc"}
# ASSUMPTION: Catastro gives "CL PALLARS", without the connector. "de" / "d'" / "del" ... is added after Carrer and
# Passatge only, where Barcelona almost always uses one; avenues, squares and the rest keep the bare name
# ("Avinguda Diagonal"), since many of those take none. Some streets will still read slightly differently from
# the street sign.
CONNECT = {"Carrer", "Passatge"}
LOWER = {"de", "del", "dels", "d'", "la", "les", "i", "l'", "el", "els", "a"}

ADDRESS_RE = re.compile(r"<AD:Address gml:id=\"[^\"]*\">.*?<base:localId>08\.900\.(\d+)\.([^.<]+)\.(\w{14})</base:localId>"
                        r".*?<AD:component xlink:href=\"#ES\.SDGC\.PD\.08\.900\.(\d+)\"", re.S)
STREET_RE = re.compile(r"<AD:ThoroughfareName gml:id=\"ES\.SDGC\.TN\.08\.900\.(\d+)\">.*?<GN:text>([^<]*)</GN:text>", re.S)


def title(words: str) -> str:
    """Title Case, with the Catalan particles lower case (not as the first word): "PONT DEL TREBALL" -> "Pont del Treball"."""
    out = []
    for i, w in enumerate(words.lower().split()):
        m = re.match(r"^(d'|l')(.+)$", w)
        if m:       # d'alaba -> d'Alaba
            out.append((m[1] if i else m[1].upper()[0] + m[1][1:]) + m[2][:1].upper() + m[2][1:])
        elif w in LOWER and i:
            out.append(w)
        else:
            out.append(w[:1].upper() + w[1:])
    return " ".join(out)


def street_label(raw: str) -> str:
    """ "CL PALLARS" -> "Carrer de Pallars"; "AV DIAGONAL" -> "Avinguda Diagonal"."""
    parts = html.unescape(raw).split()
    kind = STREET_TYPE.get(parts[0]) if parts else None
    rest = " ".join(parts[1:] if kind else parts)
    particle = None
    m = re.match(r"^(.*), (DE LA|DE LES|DE L'|DELS|DEL|DE|D'|LA|LES|EL|ELS|L')$", rest)
    if m:       # a few names put the connector last: "RD PORT, DEL" -> "Ronda del Port"
        rest, particle = m[1], m[2].lower()
    name = title(rest)
    if particle:
        name = particle + ("" if particle.endswith("'") else " ") + name
    if not kind:
        return name
    if kind in CONNECT and not (particle or "").startswith("d"):     # an article alone (l', la, el) still takes "de"
        low = name.lower()
        first = low.split()[0] if low.split() else ""
        if len(first) == 1 or first.isdigit():     # lettered or numbered streets: "Carrer E Zona Franca"
            pass
        elif low.startswith("el "):
            name = "del " + name[3:]
        elif low.startswith("els "):
            name = "dels " + name[4:]
        elif low.startswith(("la ", "les ", "l'")):
            name = "de " + name[0].lower() + name[1:]
        elif low[:1] in "aeiouhàèéíòóú":
            name = "d'" + name
        else:
            name = "de " + name
    return f"{kind} {name}"


def _number_key(n: str):
    m = re.match(r"^(\d+)", n)
    return (0, int(m[1]), n) if m else (1, 0, n)      # "S-N" (no number) last


def _number_text(n: str) -> str:
    return "s/n" if n.upper() == "S-N" else n


def labels(addresses: list[dict], streets: dict) -> dict:
    """[{street, number, plot, postcode}] -> {plot: {address, postcode, street, number, more}}."""
    by_plot = defaultdict(list)
    for a in addresses:
        by_plot[a["plot"]].append(a)
    out = {}
    for plot, rows in by_plot.items():
        count = defaultdict(int)
        for r in rows:
            count[r["street"]] += 1
        street = max(count, key=lambda s: (count[s], -int(s)))       # most addresses; ties: lowest street code
        best = min((r for r in rows if r["street"] == street), key=lambda r: _number_key(r["number"]))
        name = street_label(streets.get(street, ""))
        pc = f"{int(best['postcode']):05d}" if best["postcode"] else None
        label = f"{name} {_number_text(best['number'])}" + (f", {pc}" if pc else "")
        more = len(rows) - 1
        out[plot] = {"address": label + (f" (+{more})" if more else ""), "postcode": pc, "street": name,
                     "number": best["number"], "more": more}
    return out


def parse(text: str) -> dict:
    streets = dict(STREET_RE.findall(text))
    rows = [{"street": s, "number": n, "plot": p, "postcode": pc} for s, n, p, pc in ADDRESS_RE.findall(text)]
    return labels(rows, streets)


def build(zip_path: Path = ZIP, out: Path = OUT) -> dict:
    with zipfile.ZipFile(zip_path) as z:
        member = next(n for n in z.namelist() if n.lower().endswith(".gml"))
        text = z.open(member).read().decode("iso-8859-1")      # the file declares ISO-8859-1
    res = parse(text)
    out.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print(f"{len(res):,} plots with an address -> {out}")
    return res


_CACHE = {}


def lookup() -> dict:
    if "d" not in _CACHE:
        _CACHE["d"] = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    return _CACHE["d"]


if __name__ == "__main__":
    build()
