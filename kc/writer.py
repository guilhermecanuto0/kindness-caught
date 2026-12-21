"""Gemini assiste o vídeo e escreve o roteiro (só com fatos), os cortes e os créditos."""
import json, os, time, requests
from . import config as C

API = "https://generativelanguage.googleapis.com"

PROMPT = """You are the editor of "Kindness Caught", a channel of short vertical videos that retell REAL viral moments
of kindness, rescue and humanity, with an English voiceover and captions.

You get one source video plus its YouTube metadata. Watch the whole video (picture AND audio).

STEP 1 - Decide if it is usable. Reject (ok=false) if ANY is true:
- it is staged, scripted, acted or a skit (e.g. Dhar Mann style dramas, "social experiment" prank channels), animated or AI-made
- it is a compilation of several unrelated stories
- it is a brand commercial / advertising campaign (e.g. an airline or store marketing stunt); brands enforce copyright hard
- it shows graphic violence, gore, death, nudity, minors in distress being exploited, or anything sad without a positive turn
- the footage is mostly a news anchor / interview / talking head, with too little of the real moment (need at least ~12 s of the real moment)
- you cannot tell what actually happened

STEP 2 - If usable, write the short. Rules:
- Total voiceover 90-150 words, 6-9 beats, 35-60 seconds of video in total.
- Beat 1 is the hook: one punchy sentence that makes people need to see the end. No clickbait lies.
- Use ONLY facts visible in the video or stated in the title/description/narration of the source. Never invent names,
  places, ages, numbers or motives. If a fact is unknown, leave it out. Simple, warm, spoken American English.
- Last beat: a short emotional line or a question that invites comments.
- For each beat pick a footage window ["MM:SS", "MM:SS"] (start, end timestamps of the SOURCE video, exactly as shown
  by the video timeline) that shows what the beat says.
  Use only footage of the real moment: no title cards, end screens, subscribe screens, anchor/studio shots,
  interviews, logos or black frames. Windows may repeat. Each window 2-15 s.
- Optionally, ONE beat may instead be {"orig": ["MM:SS", "MM:SS"]} (3-12 s) to play the ORIGINAL audio when someone says
  something powerful on camera; give its exact words in "quote" (with speaker in plain words, no names you don't know).
- content_box: the rectangle of the frame that contains the real footage, as fractions [x0, y0, x1, y1] of width/height,
  EXCLUDING blurred side bars, burned-in captions/subtitles, channel logos, watermarks and lower-thirds.
  If the real footage is vertical inside a horizontal frame, give just the vertical part.
- focus_x: horizontal center (0-1, fraction of the content_box width) of the action, used when we must crop.

Return ONLY JSON:
{
 "ok": true|false,
 "reason": "why rejected or why it works (1 sentence)",
 "virality": 1-10,
 "title": "YouTube Shorts title, max 70 chars, English, curiosity + emotion, no emojis at start",
 "beats": [ {"text": "...", "window": ["00:12", "00:18"]} , {"orig": ["00:40", "00:47"], "quote": "..."} ],
 "content_box": [x0, y0, x1, y1],
 "focus_x": 0.5,
 "filmed_by": "who filmed / original creator if stated in the metadata or video, else empty",
 "description": "2-3 sentence English description of the story for the post (facts only)",
 "hashtags": ["#kindness", "..."]  (5-8)
}
"""


def _key():
    k = os.environ.get("GEMINI_API_KEY")
    if not k:
        raise SystemExit("GEMINI_API_KEY não definida")
    return k


def upload(path):
    size = os.path.getsize(path)
    r = requests.post(f"{API}/upload/v1beta/files", params={"key": _key()},
                      headers={"X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
                               "X-Goog-Upload-Header-Content-Length": str(size),
                               "X-Goog-Upload-Header-Content-Type": "video/mp4", "Content-Type": "application/json"},
                      json={"file": {"display_name": os.path.basename(path)}}, timeout=60)
    r.raise_for_status()
    url = r.headers["x-goog-upload-url"]
    with open(path, "rb") as f:
        r = requests.post(url, headers={"X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"},
                          data=f, timeout=600)
    r.raise_for_status()
    fobj = r.json()["file"]
    for _ in range(60):
        if fobj.get("state") == "ACTIVE":
            return fobj
        if fobj.get("state") == "FAILED":
            raise RuntimeError("Gemini não processou o vídeo")
        time.sleep(5)
        fobj = requests.get(f"{API}/v1beta/{fobj['name']}", params={"key": _key()}, timeout=30).json()
    raise RuntimeError("Gemini demorou demais para processar o vídeo")


def write(video_path, meta):
    f = upload(video_path)
    info = (f"SOURCE METADATA\nTitle: {meta.get('title')}\nChannel: {meta.get('channel')}\n"
            f"Views: {meta.get('view_count')}\nDuration: {meta.get('duration')} s\n"
            f"Description:\n{(meta.get('description') or '')[:3000]}")
    body = {"contents": [{"role": "user", "parts": [
                {"file_data": {"mime_type": "video/mp4", "file_uri": f["uri"]}},
                {"text": PROMPT + "\n\n" + info}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4}}
    last = None
    models = [C.GEMINI_MODEL] + [m for m in os.environ.get("GEMINI_FALLBACKS", "gemini-3.5-flash-lite").split(",") if m]
    for model in models:
        for tent in range(3):
            r = requests.post(f"{API}/v1beta/models/{model}:generateContent", params={"key": _key()},
                              json=body, timeout=300)
            if r.status_code in (429, 500, 503):
                last = r.text
                print(f"Gemini {model}: {r.status_code}, tentando de novo", flush=True)
                if r.status_code == 429:
                    break  # cota: passa para o próximo modelo
                time.sleep(15 * (tent + 1)); continue
            r.raise_for_status()
            txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            try:
                requests.delete(f"{API}/v1beta/{f['name']}", params={"key": _key()}, timeout=30)
            except Exception:
                pass
            plan = json.loads(txt)
            plan["_model"] = model
            return plan
    raise RuntimeError(f"Gemini indisponível (cota ou demanda): {last[:300] if last else ''}")


def _sec(v):
    if isinstance(v, (int, float)):
        return float(v)
    parts = [float(x) for x in str(v).strip().split(":")]
    t = 0.0
    for x in parts:
        t = t * 60 + x
    return t


def validate(plan, duration):
    """Confere o plano do Gemini e corrige janelas fora do vídeo."""
    if not plan.get("ok"):
        return False, plan.get("reason", "rejeitado")
    beats = plan.get("beats") or []
    if not 4 <= len(beats) <= 12:
        return False, "número de falas fora do padrão"
    clean = []
    # telas finais (inscreva-se, outros vídeos) costumam ocupar o fim: corta os últimos ~10%
    limit = float(duration) - min(20.0, max(3.0, 0.1 * float(duration)))
    for b in beats:
        key = "window" if "text" in b else "orig"
        if key not in b:
            continue
        try:
            s, e = [_sec(x) for x in b[key]]
        except Exception:
            continue
        s, e = max(0.0, s), min(limit, e)
        if e - s < 1.0:
            continue
        nb = dict(b); nb[key] = [round(s, 2), round(e, 2)]
        clean.append(nb)
    if sum(1 for b in clean if "text" in b) < 4:
        return False, "janelas inválidas"
    plan["beats"] = clean
    box = plan.get("content_box") or [0, 0, 1, 1]
    box = [min(1, max(0, float(v))) for v in box]
    if box[2] - box[0] < 0.2 or box[3] - box[1] < 0.3:
        box = [0, 0, 1, 1]
    plan["content_box"] = box
    plan["focus_x"] = min(1, max(0, float(plan.get("focus_x", 0.5))))
    return True, "ok"
