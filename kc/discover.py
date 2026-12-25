"""Busca candidatos: vídeos reais com muitas views que ainda não usamos."""
import json, random, re, subprocess

SKIP = re.compile(r"official (music )?video|music video|lyric|\bft\.|\bfeat\.|sketch|skit|key (&|and) peele|short film|commercial|\bad\b|\bai\b|animated|cartoon|reenact|social experiment|compilation|reunions|moments that|most heartwarming|\b\d+ incredible|\bbest of\b|random acts|\btop \d|\b\d+ (acts|times|moments|people)|#\d|dhar mann|prank|social experiment|movie|trailer|animated", re.I)
from . import config as C


def _search(q, n):
    cmd = ["yt-dlp", "--flat-playlist", "-J", f"ytsearch{n}:{q}"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if r.returncode:
        print("busca falhou:", q, r.stderr[-300:])
        return []
    return json.loads(r.stdout).get("entries", []) or []


def candidates(history, all_queries=False, per=None):
    used = {h["source_id"] for h in history}
    used |= {h["source_id"] for h in history if h.get("rejected")}
    qs = list(C.QUERIES) if all_queries else random.sample(C.QUERIES, min(C.QUERIES_PER_RUN, len(C.QUERIES)))
    seen, out = set(), []
    for q in qs:
        for e in _search(q, per or C.SEARCH_PER_QUERY):
            vid = e.get("id")
            if not vid or vid in used or vid in seen:
                continue
            seen.add(vid)
            views, dur = e.get("view_count") or 0, e.get("duration") or 0
            if views < (C.MIN_VIEWS_NO_CID if C.NO_CID else C.MIN_VIEWS) or not (C.MIN_DUR <= dur <= C.MAX_DUR):
                continue
            if SKIP.search(e.get("title") or ""):
                continue
            if C.is_big(e.get("channel") or e.get("uploader") or "", e.get("title") or ""):
                continue  # criador gigante/marca/clube: Content ID e cópia sem distribuição
            if C.NO_CID and C.is_media(e.get("channel") or e.get("uploader") or ""):
                continue  # emissora/agência: Content ID leva a receita
            if e.get("live_status") in ("is_live", "is_upcoming"):
                continue
            out.append({"id": vid, "title": e.get("title", ""), "channel": e.get("channel") or e.get("uploader") or "",
                        "views": views, "duration": dur, "query": q})
    out.sort(key=lambda x: (-C.story_score(x["title"]), -x["views"]))  # herói/salvamento primeiro
    return out
