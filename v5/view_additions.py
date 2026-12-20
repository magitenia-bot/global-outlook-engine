"""A publication KPI, not a directional or historical consensus comparison."""
import html
from datetime import date
from release_candidate import observation_id

def compare_view_ids(current_ids, baseline, today):
    if not isinstance(baseline, dict):
        return None
    try:
        prior_day = date.fromisoformat(baseline["date"])
        prior_ids = baseline["view_ids"]
        receipt = baseline["publication_verified"]
        if (prior_day > today or receipt["http_status"] != 200
            or baseline.get("release_status", "official") != "official"
            or not isinstance(prior_ids, list) or not prior_ids
            or not all(isinstance(x, str) and x for x in prior_ids)
            or len(prior_ids) != len(set(prior_ids))
            or len(prior_ids) != baseline["overall"]["view_count"]):
            return None
    except (KeyError, TypeError, ValueError):
        return None
    current = set(current_ids)
    return dict(count=len(current.difference(prior_ids)), active_count=len(current),
                baseline_date=prior_day.isoformat())

def additions_markup(result):
    if result is None:
        return '<span id="go-new-views">Nuove view incluse: n.d. (baseline ufficiale non disponibile)</span>'
    d = html.escape(date.fromisoformat(result["baseline_date"]).strftime("%d/%m/%Y"))
    return (f'<span id="go-new-views" title="Identificativi attivi non presenti '
            f'nell’edizione precedente. Non misura cambi di orientamento.">'
            f'Nuove view incluse: <strong>{result["count"]}</strong> su {result["active_count"]} '
            f'attive · rispetto all’edizione del {d}</span>')

def additions_from_views(views, baseline, today):
    if baseline is None:
        return None
    return compare_view_ids((observation_id(v) for v in views), baseline, today)
