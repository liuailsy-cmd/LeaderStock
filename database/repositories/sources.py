"""Read the evidence as returned at report time, without rerunning any queries."""
import json
from contextlib import closing
from urllib.parse import urldefrag


def _legacy_results(c, key):
    # Older turns only have SDK checkpoints. Only the last prompt at this revision belongs to key.
    row = c.execute("SELECT entries FROM research_workspaces WHERE revision=?", (key,)).fetchone()
    if not row or not row[0]:
        return []
    results = []
    for entry in json.loads(row[0]):
        msg = entry.get("message") or {}
        if msg.get("role") == "user":
            results.clear()
        elif msg.get("role") == "toolResult" and not msg.get("isError"):
            details = msg.get("details") or {}
            if details.get("references"):
                results.append(details)
    return results


def source_detail(profile, key, number):
    with closing(profile.connect()) as c:
        record = c.execute("SELECT json_extract(body,'$.activity.calls') FROM turns WHERE id=?", (key,)).fetchone()
        calls = json.loads(record[0]) if record and record[0] else []
        matches = [(call,ref) for call in calls for ref in call.get("references",[]) if ref.get("id")==number]
        legacy = _legacy_results(c,key) if any("_source" not in call for call,_ in matches) else []
    groups = []
    for call,ref in matches:
        data = call.get("_source")
        if data is None:
            for i,result in enumerate(legacy):
                if result.get("tool")==call["name"] and result["references"]==call["references"]:
                    data = legacy.pop(i).get("data")
                    break
        if not data:
            continue
        if ref.get("url"):
            for doc in data.get("documents",[]):
                if doc.get("title","")[:200]==ref.get("title") and urldefrag(doc.get("url","")).url.rstrip("/")==urldefrag(ref["url"]).url.rstrip("/"):
                    item = {k:doc[k] for k in ("title","source","published","summary","url") if k in doc}
                    if item and item not in [g["rows"][0] for g in groups]:
                        groups.append(dict(rows=[item]))
        elif data.get("rows"):
            page = data.get("page") or {}
            groups.append(dict(rows=data["rows"],total=page.get("total"),offset=page.get("offset",0),
                               params=call.get("params",{})))
    return dict(groups=groups)

