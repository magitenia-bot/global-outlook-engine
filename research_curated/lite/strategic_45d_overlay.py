"""Reconcile and add the optional 45D panel without changing the ordinary report.

On any input, format, or computation failure return the byte-identical ordinary
HTML. Preserve the source snapshot; this reader does not migrate CSV columns.
"""
import argparse
import csv
import datetime as dt
import html as markup
import io
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from strategic_45d import TOP, GROUPS, run

HEADER = ("id manager date frequency asset stance method macro micro url evidence provenance limits note").split()
PROFILE = "editorial-2.2-lite-15"
ANCHOR = '<section class="section" id="changes">'
REQUIRED = ("executive", "changes", "timeline", "houses", "matrix", "coverage", "archive", "archiveTable")

def external_url(s):
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in s):
        return False
    try:
        u = urlsplit(s)
        return bool(u.scheme == "https" and u.hostname and not u.username and not u.password)
    except ValueError:
        return False

def edition(source):
    get = lambda key: re.findall(r'<meta name="global-outlook-'+key+r'" content="([^"]+)">', source)
    if get("format") != [PROFILE]:
        raise ValueError("unapproved format for 45D")
    if any(source.count('id="'+k+'"') != 1 for k in REQUIRED):
        raise ValueError("ordinary sections missing or duplicated")
    if 'id="strategic45"' in source or 'href="#strategic45"' in source:
        raise ValueError("ordinary HTML already contains 45D")
    if source.count(ANCHOR) != 1 or source.count('<nav class="nav">') != 1:
        raise ValueError("ordinary insertion points are ambiguous")
    if len(get("date")) != 1 or len(get("view-count")) != 1:
        raise ValueError("edition metadata missing or duplicated")
    hist = re.search(r'<table id="archiveTable">.*?<tbody>(.*?)</tbody>', source, re.S)
    if not hist:
        raise ValueError("historical table missing")
    ids = re.findall(r'<tr\b[^>]*>\s*<td>([1-9]\d*)</td>', hist[1])
    if len(ids) != int(get("view-count")[0]) or len(set(ids)) != len(ids) or len(ids) != len(re.findall(r'<tr\b',hist[1])):
        raise ValueError("historical rows, count, or IDs do not reconcile")
    matrix = re.search(r'<section\b[^>]*id="matrix"[^>]*>(.*?)</section>', source, re.S)
    tab = re.search(r'<table\b[^>]*>\s*<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>', matrix[1], re.S) if matrix else None
    if not tab or len(re.findall(r'<th\b',tab[1])) != 17:
        raise ValueError("expected 16 matrix columns plus manager")
    mr = re.findall(r'<tr\b[^>]*>(.*?)</tr>', tab[2], re.S)
    if len(mr) != 15 or any(len(re.findall(r'<(?:td|th)\b', row)) != 17 for row in mr):
        raise ValueError("expected 15 matrix rows of 16 assets")
    return dt.date.fromisoformat(get("date")[0]), set(ids)

def read_evidence(snapshot):
    records = csv.reader(io.StringIO(snapshot.lstrip("\ufeff"), newline=""), delimiter=";", strict=True)
    if next(records, None) != HEADER:
        raise ValueError("unexpected CSV schema")
    clean, ids, irregular, excluded = [], set(), [], []
    for row in records:
        if not row or not re.fullmatch(r"[1-9]\d*",row[0]) or row[0] in ids:
            raise ValueError("invalid or duplicate archive ID")
        ident = row[0]
        ids.add(ident)
        if len(row) != len(HEADER):
            irregular.append(ident)
            # If all voting fields and the URL are at their original offsets,
            # text to the right of the URL is not needed for the calculation.
            # Do not infer free-text boundaries or a different URL position.
        if len(row) < 10 or not external_url(row[9].strip()):
            excluded.append(ident)
            continue
        r = dict(zip(HEADER[:10],row[:10],strict=True))
        r["url"] = r["url"].strip()
        if len(row)==len(HEADER):
            r["evidence"] = row[10]
        clean.append(r)
    return clean, ids, irregular, excluded

def badge(value):
    return "n.d." if value is None else str(value)

def panel(m, excluded):
    esc = markup.escape
    rows = []
    for asset, v in m["consensus"].items():
        momentum = v["momentum"] if v["momentum_reliable"] else None
        rows.append(f'<tr><th scope="row">{esc(asset)}</th><td>{v["positive"]}</td><td>{v["neutral"]}</td><td>{v["negative"]}</td><td>{15-v["missing"]}/15</td><td>{badge(v["direction_score"])}</td><td>{badge(momentum)} ({v["matched_managers"]})</td></tr>')
    themes = []
    for name, records in sorted(m["themes"].items(),key=lambda z:(-len(z[1]),z[0])):
        items = []
        for r in sorted(records,key=lambda r:(r["date"],int(r["id"])),reverse=True):
            fields = " · ".join(esc(r[k]) for k in ("date","manager","asset","stance","method"))
            src = esc(r["url"],quote=True)
            items.append(f'<li>{fields} · <a href="{src}" rel="noopener noreferrer" target="_blank">Fonte {r["id"]}</a></li>')
        themes.append(f'<details name="go45-areas" class="go45-area"><summary>{esc(name)} · {len(items)}</summary><ul>{"".join(items)}</ul></details>')
    total_themes = sum(map(len,m["themes"].values()))
    monthly = len(m["monthly_excluded_ids"])
    flag = f' {excluded} record senza un URL utilizzabile nella colonna prevista restano nello storico e non entrano nel 45D.' if excluded else ''
    return f'''<section class="section" id="strategic45">
    <style>#strategic45 .go45-grid{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.7rem}}#strategic45 .go45-area[open]{{grid-column:1/-1}}#strategic45 summary{{cursor:pointer}}#strategic45 details{{padding:.5rem;border:1px solid #dce5eb;border-radius:8px}}@media(max-width:720px){{#strategic45 .go45-grid{{grid-template-columns:1fr}}}}</style>
    <div class="eyebrow">Strategic Intelligence</div><h2>Consensus e sintesi strategica · 45 giorni</h2>
    <p>{m['start']} – {m['end']} · {m['exact_views']} view a data certa · {monthly} view a precisione mensile, separate dai giorni puntuali.{flag}</p>
    <p>Un voto per gestore e asset. Le indicazioni discordanti nello stesso giorno non votano. Direzione con almeno 4 gestori; copertura adeguata da 8. Momentum tra il primo e l’ultimo blocco di 15 giorni, con almeno 4 gestori in comune. Lo score direzionale non è una probabilità di rendimento.</p>
    <div class="tablewrap"><table><thead><tr><th>Asset class</th><th>Pos.</th><th>Neut.</th><th>Neg.</th><th>Copertura</th><th>Direzione</th><th>Momentum</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>
    <details><summary>Evidenze tematiche · {total_themes} view</summary><div class="go45-grid">{"".join(themes)}</div></details>
    </section>'''

def integrate(source, snapshot):
    try:
        day, base_ids = edition(source)
        rows, csv_ids, irregular, excluded = read_evidence(snapshot)
        if base_ids != csv_ids:
            raise ValueError("ordinary HTML and CSV do not contain the same archive IDs")
        if len(TOP)!=15 or len(GROUPS)!=16:
            raise ValueError("unexpected analyst scope")
        result = run(rows, day)
        if not result["exact_views"] or len(result["consensus"])!=16:
            raise ValueError("45D calculation returned no usable report")
        output = source.replace(ANCHOR,panel(result,len(excluded))+ANCHOR,1)
        output = output.replace('<nav class="nav">','<nav class="nav"><a href="#strategic45">Strategic 45D</a>',1)
        return output, {"status":"integrated","archive_ids":len(csv_ids),"exact_views":result["exact_views"],"monthly":len(result["monthly_excluded_ids"]),"themes":len(result["unmapped_ids"]),"irregular_rows":irregular,"excluded_source_ids":excluded}
    except Exception as exc:
        # Keep the existing daily output even if the add-on fails.
        return source, {"status":"fallback","reason":str(exc) if isinstance(exc,ValueError) else type(exc).__name__}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("ordinary","snapshot","output","audit"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    if len({q.resolve() for q in (a.ordinary,a.snapshot,a.output,a.audit)}) != 4:
        p.error("all paths must be different (source files stay read-only)")
    ordinary=a.ordinary.read_bytes()
    try:
        snapshot=a.snapshot.read_text(encoding="utf-8-sig")
        result,audit=integrate(ordinary.decode("utf-8"),snapshot)
        output=result.encode("utf-8") if audit["status"]=="integrated" else ordinary
    except (OSError,UnicodeError) as exc:
        output,audit=ordinary,{"status":"fallback","reason":type(exc).__name__}
    a.output.write_bytes(output)
    a.audit.write_text(json.dumps(audit,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(audit["status"])

if __name__=="__main__":
    main()
