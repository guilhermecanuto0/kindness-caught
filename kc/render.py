"""Monta o short: trechos reais + narração edge-tts + legendas grandes."""
import asyncio, json, os, re, subprocess
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from . import config as C

W, H, FPS = C.W, C.H, C.FPS


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(" ".join(cmd)[:300] + "\n" + r.stderr[-2000:])
    return r.stdout


def probe(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height:format=duration", "-of", "json", path])
    j = json.loads(out)
    s = j["streams"][0]
    return s["width"], s["height"], float(j["format"]["duration"])


def dur(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).strip())


async def _tts(text, mp3):
    c = edge_tts.Communicate(text, C.VOICE, boundary="WordBoundary")
    words = []
    with open(mp3, "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    return words


def gemini_tts(text, path):
    """Voz reserva: Gemini TTS. Tempos das palavras estimados pelo tamanho de cada palavra."""
    import base64, wave, requests
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("sem GEMINI_API_KEY para a voz reserva")
    model = os.environ.get("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
    body = {"contents": [{"parts": [{"text": "Read this like a warm, calm storyteller narrating a true story: " + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {
                "prebuiltVoiceConfig": {"voiceName": os.environ.get("GEMINI_TTS_VOICE", "Charon")}}}}}
    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                      params={"key": key}, json=body, timeout=180)
    r.raise_for_status()
    pcm = base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
    total = len(pcm) / 2 / 24000
    toks = text.split()
    weights = [len(t) + (4 if t[-1:] in ".,!?" else 1) for t in toks]
    scale, t, words = (total - 0.3) / sum(weights), 0.15, []
    for tok, wgt in zip(toks, weights):
        d = wgt * scale
        words.append((t, t + d * 0.85, tok.strip(".,!?\"")))
        t += d
    return words


async def tts(text, mp3):
    for tent in range(6):
        try:
            await asyncio.sleep(1.5)
            return await _tts(text, mp3)
        except Exception as e:
            print("tts retry", tent, str(e)[:60], flush=True)
            await asyncio.sleep(5 + 5 * tent)
    print("edge-tts fora do ar; usando a voz reserva do Gemini", flush=True)
    return gemini_tts(text, mp3)


def chunk_words(words, text):
    toks = text.split()
    out, cur, ti = [], [], 0
    for (s, e, w) in words:
        disp = w
        k = ti
        while k < len(toks) and w.lower().strip(".,!?'’\"") not in toks[k].lower():
            k += 1
        if k < len(toks):
            disp, ti = toks[k], k + 1
        cur.append((s, e, disp))
        if len(cur) >= 3 or disp[-1:] in ".,!?":
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return out


def _wrap(d, words, font, maxw):
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if cur and d.textlength(t, font=font) > maxw:
            lines.append(cur); cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def caption_png(text, path, y=1240):
    """Legenda centralizada; frases longas (falas) quebram em até 3 linhas em vez de sair da tela."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    maxw = W - 120
    size = 82
    font = ImageFont.truetype(C.FONT, size)
    while d.textlength(text, font=font) > maxw and size > 66:
        size -= 4
        font = ImageFont.truetype(C.FONT, size)
    lines = [text]
    if d.textlength(text, font=font) > maxw:
        size = 64
        while True:
            font = ImageFont.truetype(C.FONT, size)
            lines = _wrap(d, text.split(), font, maxw)
            if (len(lines) <= 3 and all(d.textlength(l, font=font) <= maxw for l in lines)) or size <= 40:
                break
            size -= 4
    lh = int(size * 1.18)
    for i, line in enumerate(lines):
        tw = d.textlength(line, font=font)
        d.text(((W - tw) / 2, y + i * lh), line, font=font, fill="white", stroke_width=8, stroke_fill="black")
    img.save(path)


def crop_expr(src_w, src_h, box, focus_x):
    x0, y0, x1, y1 = box
    cx0, cy0 = int(x0 * src_w), int(y0 * src_h)
    cw, ch = int((x1 - x0) * src_w), int((y1 - y0) * src_h)
    max_aspect = 0.9  # largura/altura máxima da janela principal
    if cw / ch > max_aspect:
        nw = int(ch * max_aspect)
        center = cx0 + focus_x * cw
        nx = int(min(max(center - nw / 2, cx0), cx0 + cw - nw))
        cx0, cw = nx, nw
    cw, ch = cw - cw % 2, ch - ch % 2
    return f"{cw}:{ch}:{cx0}:{cy0}"


def render_beat(src, crop, segs, D, out):
    total = sum(e - s for s, e in segs)
    factor = D / total if total < D else 1.0
    tmp = []
    for i, (s, e) in enumerate(segs):
        p = f"{out}.p{i}.mp4"
        vf = (f"[0:v]split[a][b];"
              f"[a]crop={crop},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.18[bg];"
              f"[b]crop={crop},scale={W}:-2[fg0];[fg0]scale='min({W},iw)':'min(1560,ih)':force_original_aspect_ratio=decrease[fg];"
              f"[bg][fg]overlay=(W-w)/2:(H-h)/2-60,setpts={factor:.4f}*(PTS-STARTPTS),fps={FPS},format=yuv420p[v]")
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{s}", "-t", f"{e - s}", "-i", src, "-filter_complex", vf,
             "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", p])
        tmp.append(p)
    lst = out + ".txt"
    with open(lst, "w") as f:
        f.writelines(f"file '{p}'\n" for p in tmp)
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-t", f"{D:.3f}",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-r", str(FPS), out])
    for p in tmp + [lst]:
        os.remove(p)


def build(src, plan, wd, out):
    wd, out, src = os.path.abspath(wd), os.path.abspath(out), os.path.abspath(src)
    os.makedirs(wd, exist_ok=True)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sw, sh, sdur = probe(src)
    crop = crop_expr(sw, sh, plan["content_box"], plan["focus_x"])
    clips, audios, caps, t = [], [], [], 0.0
    beats = plan["beats"]
    for i, b in enumerate(beats):
        clip, aud = os.path.join(wd, f"b{i:02d}.mp4"), os.path.join(wd, f"b{i:02d}.wav")
        if "text" in b:
            mp3 = os.path.join(wd, f"b{i:02d}.mp3")
            words = asyncio.run(tts(b["text"], mp3))
            D = dur(mp3) + (0.9 if i == len(beats) - 1 else 0.3)
            run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-af", f"apad=whole_dur={D:.3f}", "-ar", "48000", "-ac", "2", aud])
            for chn in chunk_words(words, b["text"]):
                caps.append((t + chn[0][0], t + chn[-1][1], " ".join(w for _, _, w in chn)))
            segs = [tuple(b["window"])]
        else:
            s, e = b["orig"]
            D = e - s
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{s}", "-t", f"{D}", "-i", src, "-vn", "-af",
                 "loudnorm=I=-16", "-ar", "48000", "-ac", "2", aud])
            if b.get("quote"):
                # sem rótulo de quem fala ("Husband: ...") e sem cortar no meio: frases longas viram 2-3 legendas seguidas
                q = re.sub(r"^\s*[A-Za-z .'-]{1,30}:\s*", "", b["quote"]).strip().strip('"')
                parts, cur = [], ""
                for w in q.split():
                    if cur and len(cur) + 1 + len(w) > 55:
                        parts.append(cur); cur = w
                    else:
                        cur = (cur + " " + w).strip()
                if cur:
                    parts.append(cur)
                span = max(0.5, D - 0.4) / max(1, len(parts))
                for k, part in enumerate(parts):
                    txt = ('"' if k == 0 else "") + part + ('"' if k == len(parts) - 1 else "...")
                    caps.append((t + 0.2 + k * span, t + 0.2 + (k + 1) * span, txt))
            segs = [(s, e)]
        render_beat(src, crop, segs, D, clip)
        clips.append(clip); audios.append(aud)
        t += D
    total = t
    caps.sort()
    blank = os.path.join(wd, "blank.png")
    Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(blank)
    lines, cur = [], 0.0
    for k, (s, e, txt) in enumerate(caps):
        nxt = caps[k + 1][0] if k + 1 < len(caps) else total
        end = min(nxt, e + 0.6) if e - s < 1.2 else min(nxt, e)
        if s > cur:
            lines.append((blank, s - cur))
        png = os.path.join(wd, f"cap{k:03d}.png")
        caption_png(txt, png)
        lines.append((png, max(0.05, end - s))); cur = end
    if total > cur:
        lines.append((blank, total - cur))
    cap_list = os.path.join(wd, "caps.txt")
    with open(cap_list, "w") as f:
        for p, d in lines:
            f.write(f"file '{p}'\nduration {d:.3f}\n")
        f.write(f"file '{lines[-1][0]}'\n")
    vl, al = os.path.join(wd, "v.txt"), os.path.join(wd, "a.txt")
    open(vl, "w").writelines(f"file '{c}'\n" for c in clips)
    open(al, "w").writelines(f"file '{a}'\n" for a in audios)
    vcat, acat = os.path.join(wd, "vcat.mp4"), os.path.join(wd, "acat.wav")
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", vl, "-c", "copy", vcat])
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", al, "-c", "copy", acat])
    run(["ffmpeg", "-v", "error", "-y", "-i", vcat, "-i", acat, "-f", "concat", "-safe", "0", "-i", cap_list,
         "-filter_complex", "[2:v]fps=30,format=rgba[c];[0:v][c]overlay=0:0:format=auto:eof_action=pass,format=yuv420p[v];"
                           "[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]",
         "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    return total


def contact_sheet(video, out):
    run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", "fps=1/3,scale=180:-1,tile=8x3", "-frames:v", "1", out])


def detect_content_box(src, duration):
    """Acha a parte do quadro com imagem de verdade (ignora faixas laterais desfocadas ou pretas).
    Mede a quantidade de bordas por coluna/linha em alguns quadros."""
    from PIL import ImageFilter
    import tempfile
    cols = rows = None
    with tempfile.TemporaryDirectory() as td:
        n = 0
        for k in range(1, 7):
            t = duration * k / 7
            p = os.path.join(td, f"f{k}.png")
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1",
                                "-vf", "scale=320:-2,format=gray", p], capture_output=True)
            if r.returncode or not os.path.exists(p):
                continue
            im = Image.open(p).filter(ImageFilter.FIND_EDGES)
            w, h = im.size
            px = im.load()
            c = [sum(px[x, y] for y in range(h)) / h for x in range(w)]
            rr = [sum(px[x, y] for x in range(w)) / w for y in range(h)]
            cols = c if cols is None else [a + b for a, b in zip(cols, c)]
            rows = rr if rows is None else [a + b for a, b in zip(rows, rr)]
            n += 1
    if not n:
        return [0, 0, 1, 1]

    def span(v):
        k = 5
        sm = [sum(v[max(0, i - k):i + k + 1]) / len(v[max(0, i - k):i + k + 1]) for i in range(len(v))]
        thr = 0.35 * sorted(sm)[int(len(sm) * 0.9)]
        idx = [i for i, x in enumerate(sm) if x >= thr]
        if not idx:
            return 0.0, 1.0
        return idx[0] / len(v), (idx[-1] + 1) / len(v)

    x0, x1 = span(cols)
    y0, y1 = span(rows)
    if x1 - x0 < 0.25:
        x0, x1 = 0.0, 1.0
    if y1 - y0 < 0.4:
        y0, y1 = 0.0, 1.0
    return [round(x0, 3), round(y0, 3), round(x1, 3), round(y1, 3)]


def merge_box(detected, gemini):
    """Usa a área medida; do Gemini só aceita cortes verticais razoáveis (tarjas em cima/embaixo)."""
    x0, y0, x1, y1 = detected
    try:
        gx0, gy0, gx1, gy1 = gemini
        if gy1 - gy0 >= 0.55:
            y0, y1 = max(y0, gy0), min(y1, gy1)
        if gx1 - gx0 >= 0.45 and gx0 >= x0 - 0.02 and gx1 <= x1 + 0.02:
            x0, x1 = max(x0, gx0), min(x1, gx1)
    except Exception:
        pass
    return [x0, y0, x1, y1]
