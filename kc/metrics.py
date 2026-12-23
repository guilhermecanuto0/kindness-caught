"""Foto das métricas do canal: views, likes e comentários de cada vídeo postado, com a idade do vídeo.
Roda ao fim de cada rodada e grava em state/metrics.json (uma linha por vídeo por foto)."""
import datetime as dt, json, os, requests
from . import config as C
from .publish import _yt_token

PATH = os.path.join(C.ROOT, "state", "metrics.json")


def snapshot():
    if not os.environ.get("YT_REFRESH_TOKEN"):
        print("métricas: sem chave do YouTube"); return
    hist = json.load(open(os.path.join(C.ROOT, "state", "history.json")))
    posts = {r["youtube"]["id"]: r for r in hist if r.get("youtube")}
    if not posts:
        return
    tok = _yt_token()
    now = dt.datetime.now(dt.timezone.utc)
    rows = json.load(open(PATH)) if os.path.exists(PATH) else []
    ids = list(posts)
    for i in range(0, len(ids), 50):
        r = requests.get("https://www.googleapis.com/youtube/v3/videos",
                         params={"part": "statistics,status", "id": ",".join(ids[i:i + 50])},
                         headers={"Authorization": f"Bearer {tok}"}, timeout=30)
        r.raise_for_status()
        for it in r.json().get("items", []):
            rec = posts[it["id"]]
            st = it.get("statistics", {})
            age_h = (now - dt.datetime.fromisoformat(rec["at"])).total_seconds() / 3600
            rows.append({"at": now.isoformat(timespec="minutes"), "video": it["id"], "variant": rec.get("variant", "v1"),
                         "source": rec.get("source_channel"), "age_h": round(age_h, 1),
                         "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                         "comments": int(st.get("commentCount", 0)), "privacy": it.get("status", {}).get("privacyStatus")})
    json.dump(rows, open(PATH, "w"), indent=0)
    print(f"métricas: {len(ids)} vídeos")


if __name__ == "__main__":
    snapshot()
