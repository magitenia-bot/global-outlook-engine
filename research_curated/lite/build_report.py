"""Build the standalone Global Outlook Lite edition from a frozen CSV."""
import argparse
import datetime as dt
import hashlib
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from integrate_inbox import HEADER, parse
from strategic_45d import GROUPS, TOP, run

ASSETS = Path(__file__).parent
ROOT = ASSETS.parent
ROME = ZoneInfo("Europe/Rome")
SIGNALS = {"positive": ("pos", "Positivo"), "neutral": ("neu", "Neutrale"), "negative": ("neg", "Negativo")}
DUPLICATES = {"310": "406", "319": "409"}
MONTHS = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()


def escape(value):
    return html.escape(str(value), quote=True)


def valid_date(value, today):
    try:
        if len(value) == 7:
            return dt.date.fromisoformat(value + "-01") <= today
        return len(value) == 10 and dt.date.fromisoformat(value) <= today
    except ValueError:
        return False


def source(url):
    try:
        if urlsplit(url).scheme == "https" and urlsplit(url).hostname:
            return f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">Fonte</a>'
    except ValueError:
        pass
    return "n.d."


def signal(value):
    css, label = SIGNALS.get(value, ("na", "n.d."))
    return f'<span class="lite-signal {css}">{label}</span>'


def table(key, headers, body):
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    return f'<div class="lite-scroll"><table id="{key}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def row(*cells, attrs=""):
    return f"<tr{attrs}>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"



RISK_SLEEVES = {
    "Azionario": ("Azionario globale", "Azionario USA", "Azionario Europa", "Azionario emergenti"),
    "Credito a rischio": ("Corporate HY USA", "Corporate HY Euro", "Obbligazionario emergenti"),
}
DEFENSIVE_GROUPS = ("Governativi USA MLT", "Governativi Euro MLT", "Oro")
STANCE_SCORE = {"positive": 1, "neutral": 0, "negative": -1}


def direction(values):
    total = sum(values)
    return (total > 0) - (total < 0)


def summarize_market(consensus):
    """Use one cross-asset vote per house, based on the canonical consensus."""
    sleeves = {label: {} for label in RISK_SLEEVES}
    manager_votes = {}
    for manager in TOP:
        for label, groups in RISK_SLEEVES.items():
            votes = [consensus[g]["votes"][manager] for g in groups if manager in consensus[g]["votes"]]
            if not votes:
                continue
            global_equity = consensus["Azionario globale"]["votes"].get(manager) if label == "Azionario" else None
            sleeves[label][manager] = STANCE_SCORE[global_equity] if global_equity else direction(STANCE_SCORE[v] for v in votes)
        available = [votes[manager] for votes in sleeves.values() if manager in votes]
        if available:
            manager_votes[manager] = direction(available)

    def totals(votes):
        values = list(votes.values())
        return {"positive": values.count(1), "neutral": values.count(0), "negative": values.count(-1), "covered": len(values)}

    counts = totals(manager_votes)
    sectors = {label: totals(votes) for label, votes in sleeves.items()}
    defensives = {g: totals({m: STANCE_SCORE[v] for m, v in consensus[g]["votes"].items()}) for g in DEFENSIVE_GROUPS}
    n = counts["covered"]
    favored = "positive" if counts["positive"] > counts["negative"] else "negative"
    dominant = n > 0 and counts[favored] * 3 >= 2 * n
    agreement = all(s["covered"] >= 3 and s[favored] > s["negative" if favored == "positive" else "positive"]
                    for s in sectors.values())
    if n < 4:
        label, confidence, tone = "View non determinabile", "Copertura insufficiente", "na"
    elif not dominant:
        label, confidence, tone = "Posizionamento misto", "Moderata" if n >= 8 else "Limitata", "neu"
    else:
        label = "Propensione al rischio" if favored == "positive" else "Prudenza sul rischio"
        if not agreement:
            label += " selettiva"
        confidence = "Alta" if n >= 10 and agreement else "Moderata" if n >= 8 and agreement else "Limitata"
        tone = "pos" if favored == "positive" else "neg"
    return {"label": label, "confidence": confidence, "tone": tone, "counts": counts, "sleeves": sectors,
            "defensives": defensives}


def market_comment(view):
    def phrase(name, votes):
        n = votes["covered"]
        if not n:
            return f"Per {name} mancano indicazioni utilizzabili."
        positive, negative = votes["positive"], votes["negative"]
        if positive == negative:
            trend = "mostra indicazioni bilanciate" if positive else "raccoglie giudizi neutrali"
        else:
            trend = "mostra un orientamento favorevole" if positive > negative else "mostra un orientamento prudente"
        return f"{name} {trend}, con {positive} favorevoli e {negative} prudenti su {n}."

    equity = phrase("L’azionario", view["sleeves"]["Azionario"])
    credit = phrase("Il credito a rischio", view["sleeves"]["Credito a rischio"])
    rates = view["defensives"]["Governativi USA MLT"]
    context = ("Sui governativi USA a medio-lungo termine i giudizi restano divisi."
               if rates["positive"] and rates["negative"] else "")
    return " ".join(part for part in (equity, credit, context) if part)


def market_motivations(consensus, records):
    """Select documented examples from the same exact-date votes used in the report."""
    examples = []
    topics = (
        ("Azionario", RISK_SLEEVES["Azionario"]),
        ("Credito a rischio", RISK_SLEEVES["Credito a rischio"]),
        ("Governativi USA a medio-lungo termine", ("Governativi USA MLT",)),
    )
    for topic, groups in topics:
        pointers = {}
        for group in groups:
            votes = consensus[group]
            for manager, keys in votes["ids"].items():
                for key in keys:
                    r = records[key]
                    evidence = r["evidence"].split(", ChatGPT ·", 1)[0].strip(" ,;.")
                    if evidence:
                        pointers[key] = (group, votes["votes"][manager], r, evidence)
        if not pointers:
            continue
        ranked = sorted(pointers.values(), key=lambda p: (p[0] == "Azionario globale", len(p[3]) >= 75, p[2]["date"], int(p[2]["id"])), reverse=True)
        directions = {example[1] for example in ranked}
        if "positive" in directions and "negative" in directions:
            chosen = [next(p for p in ranked if p[1] == stance) for stance in ("positive", "negative")]
        else:
            first = ranked[0]
            alternatives = [p for p in ranked if p[2]["manager"] != first[2]["manager"] and p[2]["url"] != first[2]["url"]]
            chosen = [first, *alternatives[:1]]
        examples.append((topic, chosen))
    return examples


def market_panel(view, start, end, consensus, records):
    c = view["counts"]
    n = c["covered"]
    confidence = view["confidence"]
    badge = confidence if confidence == "Copertura insufficiente" else "Confidenza " + confidence.lower()
    evidence = {**view["sleeves"], **view["defensives"]}
    motivation_cards = []
    for topic, examples in market_motivations(consensus, records):
        lines = []
        for group, stance, r, evidence_text in examples:
            lines.append(f'<li>{signal(stance)} <b>{escape(group)} · {escape(r["manager"])}</b> '
                         f'{escape(evidence_text)}. <small>{escape(r["date"])} · {source(r["url"])}</small></li>')
        motivation_cards.append(f'<div><h5>{escape(topic)}</h5><ul>{"".join(lines)}</ul></div>')
    motivations = (
        f'<div id="market-view-motivations"><h4>Motivazioni dei gestori</h4>{"".join(motivation_cards)}</div>'
        if motivation_cards else '<p id="market-view-motivations">Motivazioni puntuali non disponibili.</p>'
    )
    breakdown = table("market-view-evidence", ("Area", "Favorevoli", "Neutrali", "Sfavorevoli", "Case"),
                      "".join(row(escape(label), v["positive"], v["neutral"], v["negative"], f"{v['covered']}/{len(TOP)}")
                              for label, v in evidence.items()))
    return (
        f'<article class="thesis" id="market-view" aria-labelledby="market-view-title">'
        f'<p class="eyebrow">View generale dei gestori</p><h3 id="market-view-title">{escape(view["label"])}</h3>'
        f'<p><span class="lite-signal {view["tone"]}">{escape(badge)}</span>'
        f' · {n}/{len(TOP)} gestori con indicazioni utilizzabili</p>'
        f'<p>{c["positive"]} favorevoli al rischio · {c["neutral"]} neutrali o discordanti · '
        f'{c["negative"]} prudenti · {len(TOP)-n} senza indicazioni utilizzabili.</p>'
        f'<p id="market-view-comment">{escape(market_comment(view))}</p>'
        f'{motivations}'
        f'<p>Finestra del consensus {escape(start)}–{escape(end)}.</p>'
        f'<details><summary>Contributi al giudizio e metodo</summary>{breakdown}'
        '<p>Un voto per gestore. Nell’azionario prevale la view globale, se disponibile. Le posizioni regionali '
        'suppliscono in sua assenza. High yield e debito emergente compongono il credito a rischio. I segnali '
        'opposti tra azionario e credito danno un voto neutrale. Governativi e oro forniscono contesto.</p>'
        '<p>Servono almeno 4 gestori per esprimere una view direzionale e almeno due terzi dei voti complessivi '
        'nello stesso verso. La conferma dei due comparti richiede almeno 3 gestori e un saldo coerente in '
        'ognuno. La confidenza sale a moderata da 8 gestori e ad alta da 10 con la conferma dei comparti. '
        'Le fonti con precisione mensile sono riportate nel registro dedicato.</p></details></article>'
    )


def build(raw, baseline, now, prior=None):
    rows, ids, anomalies = parse(raw)
    baseline_ids = set(map(str, baseline))
    if not baseline_ids <= ids:
        raise ValueError("ID storici mancanti: " + ", ".join(sorted(baseline_ids - ids)))
    now = now.astimezone(ROME)
    records = {r[0]: dict(zip(HEADER, r)) for r in rows if len(r) == len(HEADER)}
    archive_managers = {r[1] for r in rows if len(r) > 1 and r[1].strip()}
    previous_managers = {r[1] for r in rows if r[0] in baseline_ids and len(r) > 1 and r[1].strip()}
    eligible = [
        r for key, r in records.items()
        if key not in DUPLICATES and r["manager"] in TOP
        and valid_date(r["date"], now.date()) and r["evidence"].strip()
        and source(r["url"]) != "n.d." and r["stance"] in SIGNALS
    ]
    exact = [r for r in eligible if len(r["date"]) == 10]
    analytical_day = dt.date.fromisoformat(max(r["date"] for r in exact))
    analysis = run(eligible, analytical_day)
    current_votes = analysis["consensus"]
    market_view = summarize_market(current_votes)
    added = ids - baseline_ids
    added_managers = archive_managers - previous_managers
    prior = prior or {}
    history = list(prior.get("edition_additions_history", []))
    if prior and added:
        history.append({
            "date": now.date().isoformat(),
            "edition": now.strftime("%d/%m/%Y · %H:%M"),
            "comparison": prior.get("generated_at_rome", prior["report_date"]),
            "managers_added": len(added_managers), "views_added": len(added),
        })

    def details(r):
        return row(escape(r["date"]), escape(r["manager"]), escape(r["asset"]), signal(r["stance"]),
                   escape(r["limits"] or "n.d."), source(r["url"]), escape(r["evidence"]))

    def view_table(key, data):
        return table(key, ("Data fonte", "Gestore", "Asset", "View", "Orizzonte / limiti", "Fonte", "Evidenza"),
                     "".join(details(r) for r in data))

    def view_date(r):
        return r["date"], int(r["id"])

    def cell(group, manager):
        vote = current_votes[group]["votes"].get(manager)
        refs = [records[key] for key in current_votes[group]["ids"].get(manager, [])]
        labels = []
        for r in refs:
            labels.append(f'<small><time>{escape(r["date"])}</time> · {source(r["url"])}'
                          f'<br>{escape(r["limits"] or "Orizzonte n.d.")}</small>')
        if not vote and manager in current_votes[group]["conflicts"]:
            labels.append("<small>View discordanti alla stessa data</small>")
        return signal(vote) + "".join(labels)

    matrix_rows = []
    for manager in TOP:
        matrix_rows.append(
            f'<tr data-manager="{escape(manager)}"><th scope="row">{escape(manager)}</th>'
            + "".join(f"<td>{cell(group, manager)}</td>" for group in GROUPS) + "</tr>"
        )
    filters = ('<div class="mx-controls"><label>Casa <select id="mx-manager"><option value="">Tutte</option>'
               + "".join(f"<option>{escape(m)}</option>" for m in TOP)
               + '</select></label><label>Famiglia <select id="mx-family"><option value="">Tutte</option>'
               + "".join(f"<option>{escape(f)}</option>" for f in dict.fromkeys(v[0] for v in GROUPS.values()))
               + "</select></label></div>")
    logos = json.loads((ASSETS / "editorial_logos.json").read_text(encoding="utf-8"))
    by_manager = {m: sorted([r for r in eligible if r["manager"] == m], key=view_date, reverse=True) for m in TOP}
    houses = []
    for i, manager in enumerate(sorted(TOP, key=lambda m: max((r["date"] for r in by_manager[m]), default=""), reverse=True)):
        own = by_manager[manager]
        date = own[0]["date"] if own else ""
        recent = " ".join(f'<p><b>{escape(r["asset"])}</b> {signal(r["stance"])} · {escape(r["evidence"])} {source(r["url"])}</p>' for r in own[:3])
        badges = "".join(f'<div>{escape(g)} {signal(current_votes[g]["votes"][manager])}</div>'
                         for g in GROUPS if manager in current_votes[g]["votes"])
        houses.append(
            f'<details class="lite-house" data-house-manager="{escape(manager)}" data-publication-date="{escape(date)}">'
            f'<summary><img class="lite-logo" src="{escape(logos[manager])}" alt="">'
            f'<b>{escape(manager)}</b><time>{escape(date or "n.d.")}</time></summary>'
            f'<div class="lite-house-body">{recent or "<p>Nessuna view con evidenza utilizzabile.</p>"}'
            f'<div class="lite-badges">{badges}</div>{view_table(f"house-{i}", own)}</div></details>'
        )

    def consensus_row(group, v):
        n = len(TOP) - v["missing"]
        bar = '<div class="lite-bar" aria-hidden="true">' + "".join(
            f'<span class="{SIGNALS[key][0]}" style="width:{v[key] / len(TOP):.2%}"></span>' for key in SIGNALS
        ) + "</div>"
        coverage = {"adequate": "Adeguata", "limited": "Limitata", "insufficient": "Insufficiente"}
        return row(escape(group), v["positive"], v["neutral"], v["negative"], f"{n}/{len(TOP)}",
                   escape(v["net"] if v["net"] is not None else "n.d."), coverage[v["coverage_status"]], bar)

    def archive_row(r):
        key = r[0]
        if key in anomalies:
            status = "Schema anomalo · escluso dai calcoli"
        elif key in DUPLICATES:
            status = f"Duplicato editoriale di {DUPLICATES[key]}"
        else:
            status = "Archivio"
        safe = records.get(key, {})
        return row(key, escape(r[1] if len(r) > 1 else ""), escape(r[2] if len(r) > 2 else ""),
                   escape(safe.get("asset", "")), signal(safe.get("stance")), source(safe.get("url", "")),
                   status, attrs=f' data-id="{key}"')

    archive = table("archive", ("ID", "Gestore", "Data", "Asset", "View", "Fonte", "Stato"),
                    "".join(archive_row(r) for r in sorted(rows, key=lambda r: int(r[0]))))
    exact_timeline = sorted([r for r in exact if analysis["start"] <= r["date"] <= analysis["end"]], key=view_date, reverse=True)
    monthly = sorted([r for r in eligible if len(r["date"]) == 7 and analysis["start"][:7] <= r["date"] <= analysis["end"][:7]], key=view_date, reverse=True)
    increments = table("edition-history", ("Edizione", "Precedente", "Gestori aggiunti", "ID aggiunti"),
                       "".join(row(escape(h["edition"]), escape(h["comparison"]), h["managers_added"], h["views_added"])
                               for h in reversed(history)))
    kpis = (("ID in archivio", len(ids)), ("ID aggiunti", len(added)),
            ("Righe anomale escluse", len(anomalies)), ("Case nel perimetro", len(TOP)))
    analytical_label = f"{analytical_day.day} {MONTHS[analytical_day.month - 1]} {analytical_day.year}"
    title = f"Global Outlook 4.0 Lite — {analytical_label}"
    coverage = ", ".join(f"{escape(group)} ({len(TOP) - v['missing']}/{len(TOP)})"
                         for group, v in sorted(current_votes.items(), key=lambda item: item[1]["missing"])[:4])
    sections = [
        ("executive", "Sintesi", market_panel(market_view, analysis["start"], analysis["end"], current_votes, records) + '<div class="kpis">' + "".join(f'<div class="kpi"><b>{n}</b><span>{label}</span></div>' for label, n in kpis)
         + f"<p>Le classi con più case rappresentate sono {coverage}. Le view con data mensile sono riportate nel registro dedicato.</p>"
         + "<p>Gli ID aggiunti includono integrazioni d’archivio. I record con schema anomalo restano consultabili per ID e sono esclusi da matrice e consensus.</p>"),
        ("daily-changes", "Timeline", view_table("dated-views", exact_timeline)
         + '<details class="archive"><summary>Registro a precisione mensile</summary>'
         + view_table("monthly-views", monthly) + "</details><h3>Aggiunte per edizione</h3>" + increments),
        ("houses", "House Views", '<div class="lite-houses">' + "".join(houses) + "</div>"),
        ("asset-allocation-matrix", "Matrice 15 × 16", filters + table("matrix", ("Gestore", *GROUPS), "".join(matrix_rows))),
        ("cross-reading", "Consensus", f'<p>Finestra dal {analysis["start"]} al {analysis["end"]}. Una posizione per casa e classe, sulla data esatta più recente. Le indicazioni discordanti alla stessa data restano senza voto.</p>'
         + table("consensus", ("Asset class", "+", "=", "−", "Case", "Saldo %", "Copertura", "Distribuzione"),
                 "".join(consensus_row(g, v) for g, v in current_votes.items()))),
        ("archive-section", "Archivio storico", f'<details class="archive"><summary>Apri tutte le {len(ids)} view per ID</summary>{archive}</details>'),
    ]
    meta = {
        "format": "editorial-2.2-lite-15", "view-count": len(ids), "previous-view-count": len(baseline_ids),
        "new-view-count": len(added), "date": analytical_day, "generated-at": now.isoformat(),
    }
    meta_tags = "".join(f'<meta name="global-outlook-{k}" content="{escape(v)}">' for k, v in meta.items())
    navigation = "".join(f'<a href="#{key}">{label}</a>' for key, label, _ in sections)
    panels = "".join(f'<section class="section" id="{key}"><h2>{label}</h2>{body}</section>' for key, label, body in sections)
    css = (ASSETS / "editorial_22.css").read_text(encoding="utf-8")
    script = f"""
const families = {json.dumps([v[0] for v in GROUPS.values()], ensure_ascii=False)};
const manager = document.querySelector('#mx-manager');
const family = document.querySelector('#mx-family');
function filterMatrix() {{
  for (const row of document.querySelector('#matrix').rows) {{
    row.hidden = Boolean(row.dataset.manager && manager.value && row.dataset.manager !== manager.value);
    families.forEach((value, i) => row.cells[i + 1].hidden = Boolean(family.value && value !== family.value));
  }}
}}
manager.addEventListener('change', filterMatrix);
family.addEventListener('change', filterMatrix);
window.addEventListener('load', () => {{
  if (location.hash !== '#collaudo') return;
  const matrix = document.querySelector('#matrix');
  const cards = [...document.querySelectorAll('.lite-house')];
  const archive = document.querySelector('#archive');
  const report = document.documentElement;
  const check = (condition, name) => {{ if (!condition) throw new Error(name); }};
  try {{
    check(matrix.rows.length === 16 && [...matrix.rows].every(r => r.cells.length === 17), 'matrix');
    check(cards.length === 15 && cards.every(c => c.querySelector('img').naturalWidth > 0) &&
          new Set(cards.map(c => c.dataset.houseManager)).size === 15, 'cards and logos');
    check(cards.every((c, i) => !i || cards[i - 1].dataset.publicationDate >= c.dataset.publicationDate), 'card dates');
    check(document.querySelector('#consensus').rows.length === 17, 'consensus');
    check(document.querySelector('#executive #market-view-title').textContent.trim().length > 0
          && document.querySelector('#market-view-comment').textContent.trim().length > 0
          && document.querySelector('#market-view-motivations').textContent.trim().length > 0
          && document.querySelector('#market-view-evidence').rows.length === 6, 'market view');
    check(archive.closest('details').open === false, 'archive default');
    check(getComputedStyle(document.querySelector('nav')).position === 'sticky', 'navigation');
    check(getComputedStyle(matrix.rows[0].cells[0]).position === 'sticky', 'matrix header');
    check(getComputedStyle(matrix.rows[1].cells[0]).position === 'sticky', 'manager column');
    manager.selectedIndex = 1;
    manager.dispatchEvent(new Event('change'));
    check([...matrix.tBodies[0].rows].filter(r => !r.hidden).length === 1, 'manager filter');
    family.selectedIndex = 1;
    family.dispatchEvent(new Event('change'));
    check([...matrix.rows[0].cells].some(c => c.hidden), 'family filter');
    cards[0].querySelector('summary').click();
    check(cards[0].open, 'card controls');
    cards[0].open = false;
    report.dataset.browserQa = 'passed';
  }} catch (error) {{
    report.dataset.browserQa = error.message;
  }} finally {{
    manager.selectedIndex = 0;
    family.selectedIndex = 0;
    filterMatrix();
  }}
}});
"""
    document = (f'<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<meta name="robots" content="noindex,nofollow">{meta_tags}<title>{escape(title)}</title><style>{css}</style></head>'
                f'<body><main><header><span class="eyebrow">Global Outlook 4.0 Lite</span><h1>{escape(analytical_label)}</h1>'
                f'<p>Posizionamento documentato di 15 gestori internazionali</p><div class="meta">Generato il '
                f'{now.strftime("%d/%m/%Y alle %H:%M")} · Europe/Rome</div></header>'
                f'<nav class="sticky-nav" aria-label="Sezioni">{navigation}</nav>{panels}</main><script>{script}</script></body></html>')
    qa = {
        "snapshot_sha256": hashlib.sha256(raw).hexdigest(),
        "snapshot_git_blob": hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest(),
        "html_sha256": hashlib.sha256(document.encode()).hexdigest(),
        "view_ids": sorted(ids, key=int), "added_ids": sorted(added, key=int), "anomaly_ids": anomalies,
        "eligible": len(eligible), "analytical_day": analytical_day.isoformat(), "generated_at": now.isoformat(),
        "managers": list(TOP), "manager_count": len(archive_managers), "added_manager_count": len(added_managers),
        "asset_classes": list(GROUPS), "eligible_source_count": len({r["url"] for r in eligible}),
        "daily_ids": [r["id"] for r in exact_timeline], "monthly_ids": [r["id"] for r in monthly],
        "edition_additions_history": history, "consensus": current_votes, "market_view": market_view,
    }
    return document, qa


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--pointer", type=Path)
    args = parser.parse_args()
    base = json.loads((ROOT / "latest_report_baseline.json").read_text(encoding="utf-8"))
    prior = json.loads(args.pointer.read_text(encoding="utf-8")) if args.pointer else None
    document, qa = build((ROOT / "current_views.csv").read_bytes(), base["view_ids"], dt.datetime.now(ROME), prior)
    args.destination.mkdir(parents=True, exist_ok=True)
    (args.destination / "report.html").write_text(document, encoding="utf-8")
    (args.destination / "qa.json").write_text(json.dumps(qa, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
