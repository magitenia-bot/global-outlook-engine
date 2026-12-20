"""Presentation-only age distribution of publication dates; no new votes or searches."""
import html
from collections import Counter
from datetime import date
from static_views import period

BUCKETS=(
    ("week","0–7 gg","#19734b"),
    ("month","8–30 gg","#82b64b"),
    ("recent","31–40 gg","#d4a329"),
    ("quarter","41–90 gg","#d18736"),
    ("older",">90 gg","#b45d4c"),
    ("unknown","Data incerta","#84929e"),
)
STYLE='''<style id="go-freshness-style">
.go-freshness{margin:12px 0;padding:10px 12px;border:1px solid #d5e0e7;border-radius:8px;background:#f7fafb;color:#18384f}
.go-freshness-title{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px;font-size:12px;font-weight:700}
.go-freshness-track{display:flex;height:13px;border-radius:4px;overflow:hidden;background:#dfe6eb;margin:5px 0}
.go-freshness-track i{height:100%;display:block}
.go-freshness-legend{display:flex;flex-wrap:wrap;gap:5px 12px;font-size:11px;line-height:1.55}
.go-freshness-legend span{white-space:nowrap;display:inline-flex;align-items:center;gap:4px}
.go-freshness-legend i{display:inline-block;width:9px;height:9px;border-radius:2px;flex-shrink:0}
.go-freshness.compact{padding:0;border:0;background:transparent;margin:5px 0 2px;min-width:120px}
.go-freshness.compact .go-freshness-track{height:7px}
.go-freshness.compact .go-freshness-title,.go-freshness.compact .go-freshness-legend{font-size:10px}
.go-freshness.compact .go-freshness-legend{gap:2px 6px}
</style>'''

def bucket(value,today):
    def age_band(age):
        if age<0:return "unknown"
        if age<=7:return "week"
        if age<=30:return "month"
        if age<=40:return "recent"
        if age<=90:return "quarter"
        return "older"
    try:
        # Only supported day/month precision; monthly bounds must fit the
        # same band. A current month ends no later than the report date.
        a,b=period(value)
        if a>today:return "unknown"
        if a!=b:b=min(b,today)
        lo,hi=age_band((today-b).days),age_band((today-a).days)
        return lo if lo==hi else "unknown"
    except (ValueError,TypeError,AttributeError,OverflowError):
        return "unknown"

def bar(dates,today,*,label="Freschezza delle view",compact=False,unit="view",active_only=False):
    counts=Counter(bucket(d,today) for d in dates)
    total=sum(counts.values())
    buckets=[b for b in BUCKETS if not active_only or b[0] not in ("quarter","older") or counts[b[0]]]
    esc=lambda t:html.escape(str(t),quote=True)
    klass="go-freshness"+(" compact" if compact else "")
    top=f'<div class="{klass}" data-view-count="{total}"><div class="go-freshness-title"><strong>{esc(label)}</strong><span>{total} {esc(unit)}</span></div>'
    if not total:return top+'<div class="go-freshness-track"></div><small>Nessuna view disponibile</small></div>'
    aria="; ".join(f"{name}: {counts[key]} ({100*counts[key]/total:.1f}%)" for key,name,_ in buckets)
    segments=''.join(f'<i data-age="{key}" style="width:{100*counts[key]/total:.8f}%;background:{color}" title="{esc(name)}: {counts[key]} ({100*counts[key]/total:.1f}%)"></i>' for key,name,color in buckets if counts[key])
    legend=''.join(f'<span><i style="background:{color}"></i>{esc(name)}: {counts[key]} ({100*counts[key]/total:.1f}%)</span>' for key,name,color in buckets if not compact or counts[key])
    return top+f'<div class="go-freshness-track" role="img" aria-label="{esc(aria)}">{segments}</div><div class="go-freshness-legend">{legend}</div></div>'

