"""Publica no YouTube (Shorts) e na Página do Facebook (Reels)."""
import json, os, time, requests

FB_VER = os.environ.get("FB_GRAPH_VERSION", "v23.0")


# ---------------- YouTube ----------------
def _yt_token():
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


def youtube(path, title, description, tags):
    tok = _yt_token()
    meta = {"snippet": {"title": title[:100], "description": description[:4900], "tags": tags[:15],
                        "categoryId": "22", "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": os.environ.get("YT_PRIVACY", "public"), "selfDeclaredMadeForKids": False,
                       "embeddable": True}}
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/videos",
                      params={"uploadType": "resumable", "part": "snippet,status"},
                      headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json",
                               "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(os.path.getsize(path))},
                      data=json.dumps(meta), timeout=60)
    r.raise_for_status()
    with open(path, "rb") as f:
        up = requests.put(r.headers["Location"], headers={"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4"},
                          data=f, timeout=900)
    up.raise_for_status()
    vid = up.json()["id"]
    return {"id": vid, "url": f"https://youtube.com/shorts/{vid}", "status": up.json().get("status", {})}


# ---------------- Facebook ----------------
def facebook(path, description):
    page, tok = os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"]
    base = f"https://graph.facebook.com/{FB_VER}/{page}/video_reels"
    r = requests.post(base, data={"upload_phase": "start", "access_token": tok}, timeout=60)
    r.raise_for_status()
    vid = r.json()["video_id"]
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        up = requests.post(f"https://rupload.facebook.com/video-upload/{FB_VER}/{vid}",
                           headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)},
                           data=f, timeout=900)
    up.raise_for_status()
    fin = requests.post(base, data={"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                                    "description": description[:2200], "access_token": tok}, timeout=60)
    fin.raise_for_status()
    # espera o processamento terminar (não bloqueia se demorar)
    for _ in range(20):
        st = requests.get(f"https://graph.facebook.com/{FB_VER}/{vid}", params={"fields": "status", "access_token": tok},
                          timeout=30).json().get("status", {})
        if st.get("video_status") in ("ready", "published") or st.get("publishing_phase", {}).get("status") == "complete":
            break
        if st.get("video_status") == "error":
            raise RuntimeError(f"Facebook rejeitou o vídeo: {st}")
        time.sleep(15)
    return {"id": vid, "url": f"https://www.facebook.com/reel/{vid}"}
