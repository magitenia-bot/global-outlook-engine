"""Read-only V5 release adapter. Never writes a Git ref or sends email.

Stage from the exact verified shadow artifact; finalize only inside the
same-day Rome daily release (07:00 target), after a byte-identical private HTTPS publication.
The caller applies the prepared JSON files with SHA/lease checks and rollback.
"""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo
from static_views import ASSETS, canonical, window_status, MAX_VIEW_AGE_DAYS
from consensus import consensus
from assessment import classify, overview, coverage_counts
from publication import Structure, SECTIONS

ROME = ZoneInfo("Europe/Rome")
PRIVATE_BASE = "https://private-report-center-publisher.onrender.com/r/"
SHADOW_BASE = "https://global-outlook-v5-shadow.onrender.com/"
STANCES = ("positive", "neutral", "negative")

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def observation_id(v):
    if v.get("legacy_id") is not None:
        return str(v["legacy_id"])
    # Stable derived identifier for a new view; original document ID retained.
    if not v.get("document_hash"):
        raise ValueError("Missing new document identity")
    fields = [v.get(k) for k in ("asset","horizon","mandate","team","view_kind","comparator","stance")]
    return "new:" + v["document_hash"] + ":" + digest(encoded(fields).encode())

def distribution(roster, views):
    groups = defaultdict(list)
    for v in views:
        if v.get("view_kind") not in ("relative","fund","unclassified"):
            asset = v.get("canonical_asset") or canonical(v)
            if asset in ASSETS:
                groups[v["manager"],asset].append(v)
    profiles = []
    for asset in ASSETS:
        counts = Counter({k:0 for k in (*STANCES,"mixed","missing")})
        for manager in roster:
            items = groups[manager,asset]
            stances = {v["stance"] for v in items}
            if not stances:
                counts["missing"] += 1
            elif len(stances) != 1 or any(v.get("active_conflict") for v in items):
                counts["mixed"] += 1
            else:
                counts[next(iter(stances))] += 1
        judgment, signal = classify(counts)
        profiles.append(dict(asset=asset,counts=dict(counts),signal=signal,judgment=judgment))
    return profiles

def stage(analysis, manifest, receipt, raw):
    day = date.fromisoformat(analysis["analysis_as_of"])
    if (analysis["max_view_age_days"] != MAX_VIEW_AGE_DAYS or
        analysis["analysis_cutoff"] != (day-timedelta(days=MAX_VIEW_AGE_DAYS)).isoformat()):
        raise ValueError("Incorrect rolling window")
    edition = manifest["edition"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", edition):
        raise ValueError("Invalid edition")
    if (receipt.get("status") != "verified" or
        any(receipt.get(k) != manifest.get(k) for k in ("edition","date","relative_path","sha256","size")) or
        manifest["relative_path"] != f"editions/{edition}.html" or
        receipt.get("url") != SHADOW_BASE + manifest["relative_path"] or
        manifest["date"] != day.isoformat() or len(raw) != manifest["size"] or digest(raw) != manifest["sha256"]):
        raise ValueError("Missing exact verified shadow publication")
    html = raw.decode("utf-8")
    parser = Structure(); parser.feed(html)
    if not SECTIONS <= parser.ids:
        raise ValueError("Missing report sections")
    stamp = re.search(r"<p>(" + day.isoformat() + r"T[^<]+)</p>", html)
    if not stamp or datetime.fromisoformat(stamp[1]).astimezone(ROME).date() != day:
        raise ValueError("HTML date mismatch")
    views = analysis["active_views"]
    scope = sorted(v["manager"] for v in analysis["coverage"])
    if len(scope) != 30 or len(set(scope)) != 30 or any(
       v["manager"] not in scope or window_status(v["publication_date"], day) != "eligible" for v in views):
        raise ValueError("Invalid roster or active date")
    if consensus(views,today=day) != analysis["consensus"]:
        raise ValueError("Consensus mismatch")
    ids = [observation_id(v) for v in views]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate view identity")
    groups = [g for g in analysis["consensus"] if g["status"] == "comparable_consensus"]
    profiles = distribution(scope, views)
    active_count,contributing_count=coverage_counts(scope,views)
    lead, notes = overview(profiles,len(scope),len(groups),active_count=active_count,contributing_count=contributing_count)
    # GSI 1.0 labels a plurality as prevailing, and accepts only two votes.
    # Export only actual comparable groups with strict majority; never feed
    # descriptive counts or conflicting groups to that legacy interface.
    compatible = {}
    for g in groups:
        if g["votes"] < 3 or g["votes"] != sum(g[k] for k in STANCES):
            raise ValueError("Invalid comparable group")
        if g["conflicts"] or max(g[k] for k in STANCES)*2 <= g["votes"]:
            continue
        name = " · ".join(str(g[k]) for k in ("asset","horizon","team","view_kind","comparator") if g[k])
        if name in compatible:
            raise ValueError("Duplicate comparable group label")
        compatible[name] = {**{k:g[k] for k in STANCES},"covered":g["votes"]}
    label = ("Global Outlook 5.0 — consensus comparabile non disponibile" if not groups else
             "Global Outlook 5.0 — consensus distinti per ambito, nessun orientamento aggregato")
    signal_counts = dict(Counter(p["signal"] for p in profiles))
    return dict(edition=edition, date=day.isoformat(), produced_at_local=stamp[1],
      release_status="candidate_not_official", scope=scope, view_ids=ids,
      overall=dict(view_count=len(views),manager_count=len({v["manager"] for v in views}),
                   comparable_group_count=len(groups),scope_manager_count=len(scope)),
      html_sha256=manifest["sha256"],html_size=manifest["size"],analysis_sha256=digest(encoded(analysis).encode()),
      shadow_publication=receipt,
      publication_verified=dict(http_status=None,analytical_day=day.isoformat()),
      market_view=dict(label=label,confidence="Non determinabile a livello aggregato",tone="missing",
                       counts=dict(positive=0,neutral=0,negative=0,covered=0),
                       sleeves=compatible,defensives={}),
      descriptive_view=dict(label=lead,notes=notes,segment_signals=signal_counts,profiles=profiles),
      comparable_groups=groups,analysis_cutoff=analysis["analysis_cutoff"])

def publication_version(candidate, raw):
    """Promote only visual release labels; retain the exact underlying analysis and timestamp."""
    if digest(raw) != candidate["html_sha256"] or len(raw) != candidate["html_size"]:
        raise ValueError("Source HTML digest mismatch")
    html = raw.decode("utf-8")
    if "<title>Global Outlook 5 — Shadow</title>" not in html:
        return candidate, raw
    replacements = (
        ('<title>Global Outlook 5 — Shadow</title>', '<meta name="global-outlook-format" content="5.0-static-40d"><title>Global Outlook 5.0</title>'),
        ('Global Outlook 5.0 · Collaudo', 'Global Outlook 5.0 · Fotografia statica'),
        ('Osservazioni e consensus shadow', 'Osservazioni e consensus'),
        ('Edizione diagnostica shadow; continuità automatica non certificata.', 'Continuità automatica da monitorare; stato della pubblicazione verificato separatamente.'),
    )
    for before, after in replacements:
        if html.count(before) != 1:
            raise ValueError("Unexpected shadow layout; refuse transformation")
        html = html.replace(before, after, 1)
    report = html.encode("utf-8")
    return dict(candidate,source_html_sha256=candidate["html_sha256"],
                presentation_transform="release-labels-only-v1",html_sha256=digest(report),
                html_size=len(report)), report

def finalize(candidate, raw, previous_baseline, previous_pointer, private_url, *, now=None, opener=urlopen, private_receipt=None, extraordinary=False):
    # The scheduled release may need several minutes for build and deployment.
    now = (now or datetime.now(ROME)).astimezone(ROME)
    if (now.hour < 7 and not (extraordinary and now.date().isoformat() in ("2026-12-20", "2026-12-26"))) or candidate["date"] != now.date().isoformat():
        raise ValueError("Official daily release requires the same Rome date at or after 07:00")
    if candidate.get("release_status") != "candidate_not_official":
        raise ValueError("Expected a candidate, not an already promoted baseline")
    if "· Collaudo" in raw.decode("utf-8") or "<title>Global Outlook 5 — Shadow" in raw.decode("utf-8"):
        raise ValueError("Diagnostic HTML cannot be promoted")
    if digest(raw) != candidate["html_sha256"] or len(raw) != candidate["html_size"]:
        raise ValueError("Candidate HTML mismatch")
    if not re.fullmatch(re.escape(PRIVATE_BASE)+r"cap-[a-f0-9]{48}",private_url):
        raise ValueError("Expected existing private publisher's new immutable capability path")
    if previous_baseline["date"] >= candidate["date"] or previous_pointer["analytical_baseline_date"] >= candidate["date"]:
        raise ValueError("Already published or invalid predecessor")
    if private_receipt is None:
        with opener(private_url,timeout=30) as response:
            if response.status != 200 or response.geturl() != private_url or response.read(len(raw)+1)!=raw:
                raise ValueError("Private HTTPS publication not byte-identical")
        checked = now.astimezone(ZoneInfo("UTC")).isoformat()
    else:
        # Receipt must be downloaded from the successful, exact-commit
        # private publisher workflow by the scheduled release operator.
        checked = private_receipt["checked_at_utc"]
        instant = datetime.fromisoformat(checked)
        if (instant.tzinfo is None or instant.astimezone(ROME).date() != now.date()
            or (instant.astimezone(ROME).hour < 7 and not (extraordinary and now.date().isoformat() in ("2026-12-20", "2026-12-26"))) or instant > now
            or private_receipt.get("url") != private_url or private_receipt.get("http_status") != 200
            or private_receipt.get("sha256") != digest(raw) or private_receipt.get("size") != len(raw)
            or not re.fullmatch(r"[a-f0-9]{40}",private_receipt.get("commit",""))):
            raise ValueError("Private workflow receipt mismatch")
    verified = dict(http_status=200,analytical_day=candidate["date"],html_sha256=candidate["html_sha256"],
                    checked_at_utc=checked,matrix=[30,16],
                    generated_at=candidate["produced_at_local"])
    if private_receipt is not None:
        verified["publisher_verified_commit"] = private_receipt["commit"]
    baseline = dict(candidate,release_status="official",version=int(previous_baseline["version"])+1,
                    publication_verified=verified,
                    release_mode=f"extraordinary_authorized_{now.date().isoformat()}" if extraordinary else "daily_0700",
                    report_source=dict(publisher_repository="magitenia-bot/trading-system-professional",
                        publisher_branch="report-center-publisher",pointer_path="publisher/global_outlook_current.json"))
    # No private capability URL in the public engine's baseline.
    slug = private_url.rsplit("/",1)[1]
    pointer = dict(schema_version=1,checkpoint=f"GO-V5-{candidate['edition']}",
      report_date=candidate["date"],analytical_baseline_date=candidate["date"],
      display_name=f"Global Outlook 5.0 — {candidate['date']}",report_url=private_url,
      report_path=f"publisher/reports/{slug}.html",html_sha256=candidate["html_sha256"],
      report_html_blob_sha=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),
      analysis_sha256=candidate["analysis_sha256"],
      total_views=candidate["overall"]["view_count"],scope_manager_count=30,
      manager_label_count=candidate["overall"]["manager_count"],active_top30=candidate["scope"],
      presentation_version="5.0-static-40d",generated_at=candidate["produced_at_local"],
      asset_class_matrix=dict(enabled=True,manager_count=30,asset_class_count=16),
      publication_verified=verified,market_view=candidate["market_view"],previous_report_path=previous_pointer["report_path"],
      previous_report_date=previous_pointer["report_date"])
    if extraordinary:
        pointer["release_mode"] = baseline["release_mode"]
    return dict(baseline=baseline,pointer=pointer,rollback=dict(baseline=previous_baseline,pointer=previous_pointer))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command",choices=["stage","finalize"])
    parser.add_argument("--artifact",type=Path,required=True)
    parser.add_argument("--previous-baseline",type=Path)
    parser.add_argument("--previous-pointer",type=Path)
    parser.add_argument("--private-url")
    parser.add_argument("--private-receipt",type=Path)
    parser.add_argument("--extraordinary-2026-12-20",action="store_true")
    parser.add_argument("--report-output",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    root=a.artifact
    raw=(root/"shadow-report.html").read_bytes()
    candidate=stage(read(root/"shadow-consensus.json"),read(root/"shadow-manifest.json"),
                    read(root/"shadow-publication.json"),raw)
    candidate,raw=publication_version(candidate,raw)
    if a.report_output: a.report_output.write_bytes(raw)
    result=candidate if a.command=="stage" else finalize(candidate,raw,read(a.previous_baseline),
                                                        read(a.previous_pointer),a.private_url,
                                                        private_receipt=read(a.private_receipt) if a.private_receipt else None,
                                                        extraordinary=a.extraordinary_2026_12_20)
    a.output.write_text(encoded(result),encoding="utf-8")

if __name__=="__main__":
    main()
