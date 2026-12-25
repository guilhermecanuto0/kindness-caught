"""Um ciclo: acha um vídeo viral real, escreve, monta e publica."""
import argparse, datetime as dt, json, os, shutil, subprocess, sys, traceback
from . import config as C, discover, writer, render, publish, stock


class Reject(Exception):
    """Vídeo recusado na checagem final (não é falha técnica)."""


def load_history():
    if os.path.exists(C.STATE):
        return json.load(open(C.STATE))
    return []


def save_history(h):
    os.makedirs(os.path.dirname(C.STATE), exist_ok=True)
    json.dump(h, open(C.STATE, "w"), indent=1, ensure_ascii=False)


def yt_dlp_base():
    return ["yt-dlp", "--no-warnings", "--no-playlist"]


def download(vid, wd):
    os.makedirs(wd, exist_ok=True)
    url = f"https://www.youtube.com/watch?v={vid}"
    out = os.path.join(wd, "src.mp4")
    r = subprocess.run(yt_dlp_base() + ["-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
                                        "--merge-output-format", "mp4", "--write-info-json",
                                        "-o", os.path.join(wd, "src.%(ext)s"), url],
                       capture_output=True, text=True, timeout=900)
    if r.returncode or not os.path.exists(out):
        raise RuntimeError("download falhou: " + r.stderr[-500:])
    meta = json.load(open(os.path.join(wd, "src.info.json")))
    proxy = os.path.join(wd, "proxy.mp4")
    render.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-vf", "scale=-2:480", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "30", "-c:a", "aac", "-b:a", "64k", proxy])
    return out, proxy, meta


def get_source(vid, wd):
    """Do estoque (padrão) ou, com KC_SOURCE=youtube, direto do YouTube (só no Mac)."""
    if os.environ.get("KC_SOURCE", "stock") == "youtube":
        return download(vid, wd)
    src, meta = stock.fetch(vid, wd)
    proxy = os.path.join(wd, "proxy.mp4")
    render.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", "scale=-2:480", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "30", "-c:a", "aac", "-b:a", "64k", proxy])
    return src, proxy, meta


def credits(plan, meta):
    by = (plan.get("filmed_by") or "").strip()
    ch = meta.get("channel") or meta.get("uploader") or ""
    url = meta.get("webpage_url") or f"https://www.youtube.com/watch?v={meta.get('id')}"
    lines = [f"🎥 Credit: {by}" if by and by.lower() != ch.lower() else f"🎥 Credit: {ch}",
             f"Original video: \"{meta.get('title')}\" by {ch} (YouTube)", url,
             "All rights belong to the original owners. Voiceover and edit by Kindness Caught.",
             "If you own this clip and want it credited differently or removed, message us and we'll do it right away."]
    return "\n".join(lines)


def post_text(plan, meta):
    tags = [t if t.startswith("#") else "#" + t for t in (plan.get("hashtags") or [])][:8]
    if "#shorts" not in [t.lower() for t in tags]:
        tags.append("#shorts")
    desc = (plan.get("description") or "").strip()
    return desc, credits(plan, meta), tags


def run_once(force_id=None, dry=False, max_tries=5):
    if not dry and not (os.environ.get("YT_REFRESH_TOKEN") or os.environ.get("FB_PAGE_TOKEN")):
        print("sem chaves de YouTube/Facebook: rodando só como teste, sem gastar o estoque")
        dry = True
    hist = load_history()
    # o cron do GitHub chega a atrasar horas: um disparo agendado logo depois de um post vira duplicado
    if not dry and not force_id and os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        posts = [r["at"] for r in hist if r.get("youtube") or r.get("facebook")]
        if posts:
            gap = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(max(posts))
            if gap < dt.timedelta(minutes=150):
                print(f"último post há {int(gap.total_seconds() // 60)} min: agendamento atrasado, pulando")
                return "pulado"
    from_stock = os.environ.get("KC_SOURCE", "stock") == "stock"
    if force_id:
        cands = [{"id": force_id}]
    elif from_stock:
        done = {h["source_id"] for h in hist}
        tri = json.load(open(os.path.join(C.ROOT, "state", "triagem.json"))) if os.path.exists(os.path.join(C.ROOT, "state", "triagem.json")) else {}
        done |= {v for v, x in tri.items() if not x.get("ok")}
        # aprovados na triagem primeiro (mais antigos antes), depois os ainda não julgados
        its = [v for v in stock.items() if v not in done]
        pool = lambda v: tri.get(v, {}).get("pool", "nocid")
        if C.VARIANT == "v1":
            v1 = [v for v in its if pool(v) == "v1" and tri[v].get("ok")]
            if v1:
                its = v1
            else:
                C.VARIANT, C.NO_CID = C.alternate_variant(hist), True
                print("sem fonte de TV aprovada para o controle v1: segue com", C.VARIANT)
        if C.VARIANT != "v1":
            its = [v for v in its if pool(v) != "v1"]
        print("variante desta rodada:", C.VARIANT)
        # aprovados primeiro; entre eles, histórias de herói/salvamento antes das de surpresa/reencontro
        cands = [{"id": v} for v in sorted(its, key=lambda v: (0 if tri.get(v, {}).get("ok") else 1,
                                                                 -C.story_score(tri.get(v, {}).get("title") or "")))]
    else:
        cands = discover.candidates(hist)
    print(f"{len(cands)} candidatos" + (" no estoque" if from_stock else ""))
    if from_stock and len(cands) < 4:
        print("::warning::Estoque baixo: ligue o Mac ou rode 'python3 -m kc.stock fill'")
    tries = 0
    for cand in cands:
        if tries >= max_tries:
            break
        vid = cand["id"]
        wd = os.path.join(C.WORK, vid)
        print(f"\n== {vid}", flush=True)
        try:
            src, proxy, meta = get_source(vid, wd)
            print(f"   {meta.get('view_count') or 0:,} views | {meta.get('title')} | canal: {meta.get('channel')}", flush=True)
            if C.is_big(meta.get("channel") or meta.get("uploader") or "", meta.get("title") or ""):
                print("recusado: criador grande ou marca (Content ID)")
                hist.append({"source_id": vid, "rejected": True, "reason": "criador grande ou marca",
                             "at": dt.datetime.now(dt.timezone.utc).isoformat()})
                save_history(hist)
                if from_stock and not dry:
                    stock.remove(vid)
                shutil.rmtree(wd, ignore_errors=True)
                continue
            if C.NO_CID and C.is_media(meta.get("channel") or meta.get("uploader") or ""):
                print("recusado: canal de emissora/agência (Content ID)")
                hist.append({"source_id": vid, "rejected": True, "reason": "fonte com Content ID (v2)",
                             "at": dt.datetime.now(dt.timezone.utc).isoformat()})
                save_history(hist)
                if from_stock and not dry:
                    stock.remove(vid)
                shutil.rmtree(wd, ignore_errors=True)
                continue
            tries += 1
            plan = writer.write(proxy, meta)
            ok, why = writer.validate(plan, meta.get("duration") or render.probe(src)[2])
            print("Gemini:", ok, why, "|", plan.get("reason"))
            if not ok:
                hist.append({"source_id": vid, "rejected": True, "reason": why, "at": dt.datetime.now(dt.timezone.utc).isoformat()})
                save_history(hist)
                if from_stock and not dry:
                    stock.remove(vid)
                shutil.rmtree(wd, ignore_errors=True)
                continue
            json.dump(plan, open(os.path.join(wd, "plan.json"), "w"), indent=1, ensure_ascii=False)
            out_dir = os.path.join(C.ROOT, "out"); os.makedirs(out_dir, exist_ok=True)
            out = os.path.join(out_dir, f"{dt.datetime.now(dt.timezone.utc):%Y%m%d-%H%M}-{vid}.mp4")
            detected = render.detect_content_box(src, render.probe(src)[2])
            plan["content_box"] = render.merge_box(detected, plan.get("content_box"))
            print("área do vídeo:", detected, "->", plan["content_box"])
            length = render.build(src, plan, os.path.join(wd, "render"), out)
            render.contact_sheet(out, out.replace(".mp4", ".jpg"))
            for rodada in range(2):  # checagem visual: texto do vídeo original ou tela final
                try:
                    q = writer.qa(out.replace(".mp4", ".jpg"))
                except Exception as e:
                    print("checagem visual indisponível:", str(e)[:120]); break
                print("checagem visual:", q)
                if q.get("end_screen"):
                    raise Reject("tela final/miniaturas no vídeo")
                if q.get("bad_framing") and rodada == 0:
                    plan["content_box"] = detected
                    plan["focus_x"] = 0.5
                    print("enquadramento ruim; voltando para a área inteira")
                    length = render.build(src, plan, os.path.join(wd, "render2"), out)
                    render.contact_sheet(out, out.replace(".mp4", ".jpg"))
                    continue
                if not q.get("source_text"):
                    if q.get("bad_framing"):
                        raise Reject("enquadramento ruim")
                    break
                if rodada == 1:
                    raise Reject("texto do vídeo original não sai")
                x0, y0, x1, y1 = plan["content_box"]
                where = q.get("text_where", "bottom")
                if where in ("bottom", "both", "none"):
                    y1 = y0 + (y1 - y0) * 0.72
                if where in ("top", "both"):
                    y0 = y0 + (y1 - y0) * 0.15
                plan["content_box"] = [x0, y0, x1, y1]
                print("recortando de novo:", plan["content_box"])
                length = render.build(src, plan, os.path.join(wd, "render2"), out)
                render.contact_sheet(out, out.replace(".mp4", ".jpg"))
            if length < 28:
                raise Reject(f"vídeo curto demais ({length:.0f} s)")
            desc, cred, tags = post_text(plan, meta)
            title = plan["title"].strip()
            full = f"{desc}\n\n{cred}\n\n{' '.join(tags)}"
            open(out.replace(".mp4", ".txt"), "w").write(f"{title}\n\n{full}\n")
            try:
                stock.save_output([out, out.replace(".mp4", ".jpg"), out.replace(".mp4", ".txt")])
            except Exception as e:
                print("não guardou o vídeo no Release:", str(e)[:200])
            rec = {"variant": C.VARIANT, "source_id": vid, "source_title": meta.get("title"), "source_channel": meta.get("channel"),
                   "source_views": meta.get("view_count"), "title": title, "length": round(length, 1),
                   "at": dt.datetime.now(dt.timezone.utc).isoformat(), "file": os.path.basename(out)}
            if not dry:
                if os.environ.get("YT_REFRESH_TOKEN"):
                    try:
                        rec["youtube"] = publish.youtube(out, title, full, [t.strip("#") for t in tags])
                        print("YouTube:", rec["youtube"]["url"])
                    except Exception as e:
                        rec["youtube_error"] = str(e)[:500]; print("YouTube falhou:", e)
                if os.environ.get("FB_PAGE_TOKEN"):
                    try:
                        rec["facebook"] = publish.facebook(out, f"{title}\n\n{full}")
                        print("Facebook:", rec["facebook"]["url"])
                    except Exception as e:
                        rec["facebook_error"] = str(e)[:500]; print("Facebook falhou:", e)
            if not dry:
                hist.append(rec)
                save_history(hist)
                if from_stock:
                    stock.remove(vid)
            shutil.rmtree(wd, ignore_errors=True)
            return rec
        except Reject as e:
            print("recusado:", e)
            hist.append({"source_id": vid, "rejected": True, "reason": str(e), "at": dt.datetime.now(dt.timezone.utc).isoformat()})
            save_history(hist)
            if from_stock and not dry:
                stock.remove(vid)
            shutil.rmtree(wd, ignore_errors=True)
        except Exception as e:
            # falha técnica (download, rede, render): não marca o vídeo como recusado
            traceback.print_exc()
            shutil.rmtree(wd, ignore_errors=True)
            if "Gemini indisponível" in str(e):
                print("::warning::Gemini sem cota/indisponível; parando a rodada para não gastar o estoque")
                break
            if "Sign in to confirm" in str(e):
                print("YouTube recusou o download neste servidor; parando a rodada")
                break
    print("nenhum candidato aproveitável nesta rodada")
    return None


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", help="força um vídeo do YouTube (id)")
    ap.add_argument("--dry", action="store_true", help="monta mas não publica")
    a = ap.parse_args()
    rec = run_once(a.id, a.dry)
    sys.exit(0 if rec else 1)
