"""Estoque de vídeos-fonte guardado num Release do GitHub ("estoque").

O Mac enche o estoque (python3 -m kc.stock fill); o GitHub consome (main.py).
Cada vídeo vira dois arquivos no Release: ID.mp4 e ID.json (metadados enxutos).
"""
import json, os, subprocess, sys, tempfile
from . import config as C

TAG = "estoque"
REPO = os.environ.get("KC_REPO", "guilhermecanuto0/kindness-caught")
# 26/12: o código ficou público; os vídeos (de terceiros) moram num repositório privado só de arquivos
ASSETS = os.environ.get("KC_ASSETS_REPO", "guilhermecanuto0/kindness-caught-arquivos")
TARGET = int(os.environ.get("KC_STOCK_TARGET", "60"))  # 25/12: estoque para ~10 dias (40 posts) com folga para a triagem
KEEP = ["id", "title", "channel", "uploader", "view_count", "duration", "description", "webpage_url", "upload_date"]


def gh(*args, check=True):
    extra = [] if args[0] == "api" else ["-R", ASSETS]
    r = subprocess.run(["gh", *args, *extra], capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"gh {' '.join(args)}: {r.stderr[-400:]}")
    return r


def ensure_release():
    if gh("release", "view", TAG, check=False).returncode:
        gh("release", "create", TAG, "--title", "Estoque de vídeos-fonte", "--prerelease",
           "--notes", "Vídeos baixados pelo Mac, consumidos pelas rodadas do GitHub. Não editar à mão.")


def items():
    """Vídeos completos no estoque, do mais antigo para o mais novo."""
    ensure_release()
    j = json.loads(gh("release", "view", TAG, "--json", "assets").stdout)
    assets = sorted(j["assets"], key=lambda a: a.get("createdAt", ""))
    names = {a["name"] for a in assets}
    out = []
    for a in assets:
        if a["name"].endswith(".json"):
            vid = a["name"][:-5]
            if f"{vid}.mp4" in names:
                out.append(vid)
    return out


def fetch(vid, wd):
    os.makedirs(wd, exist_ok=True)
    gh("release", "download", TAG, "-p", f"{vid}.mp4", "-p", f"{vid}.json", "-D", wd, "--clobber")
    os.replace(os.path.join(wd, f"{vid}.mp4"), os.path.join(wd, "src.mp4"))
    return os.path.join(wd, "src.mp4"), json.load(open(os.path.join(wd, f"{vid}.json")))


def save_output(paths, keep=24):
    """Guarda o vídeo final (e a ficha) no Release "saida", mantendo só os últimos `keep` arquivos."""
    tag = "saida"
    if gh("release", "view", tag, check=False).returncode:
        gh("release", "create", tag, "--title", "Vídeos montados", "--prerelease",
           "--notes", "Cada rodada guarda aqui o vídeo final, a folha de quadros e o texto do post.")
    gh("release", "upload", tag, *paths, "--clobber")
    j = json.loads(gh("release", "view", tag, "--json", "assets").stdout)
    old = sorted(j["assets"], key=lambda a: a.get("createdAt", ""))[:-keep]
    for a in old:
        gh("release", "delete-asset", tag, a["name"], "-y", check=False)


def remove(vid):
    for ext in ("mp4", "json"):  # "--": IDs do YouTube podem começar com "-" e virariam opção do gh
        subprocess.run(["gh", "release", "delete-asset", "-R", ASSETS, "-y", "--", TAG, f"{vid}.{ext}"], capture_output=True)


def _download(vid, wd):
    url = f"https://www.youtube.com/watch?v={vid}"
    r = subprocess.run(["yt-dlp", "--no-warnings", "--no-playlist",
                        "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*[height<=1080]+ba/b",
                        "--merge-output-format", "mp4", "--write-info-json",
                        "-o", os.path.join(wd, f"{vid}.%(ext)s"), url], capture_output=True, text=True, timeout=900)
    mp4, info = os.path.join(wd, f"{vid}.mp4"), os.path.join(wd, f"{vid}.info.json")
    if r.returncode or not os.path.exists(mp4):
        raise RuntimeError(r.stderr[-300:])
    meta = json.load(open(info))
    slim = {k: meta.get(k) for k in KEEP}
    js = os.path.join(wd, f"{vid}.json")
    json.dump(slim, open(js, "w"), ensure_ascii=False)
    return mp4, js


def fill(target=TARGET):
    """Roda no Mac: completa o estoque até `target` vídeos."""
    from . import discover
    hist = json.loads(gh("api", f"repos/{REPO}/contents/state/history.json",
                         "-H", "Accept: application/vnd.github.raw").stdout or "[]")
    tri = json.loads(gh("api", f"repos/{REPO}/contents/state/triagem.json", "-H", "Accept: application/vnd.github.raw",
                        check=False).stdout or "{}")
    if not isinstance(tri, dict) or "message" in tri:
        tri = {}
    done = {h["source_id"] for h in hist} | {v for v, x in tri.items() if not x.get("ok")}
    have = items()
    for v in [v for v in have if v in done]:  # já usado ou recusado (ex.: em rodada de teste): só ocupa lugar
        remove(v); print("- tirado do estoque (já julgado):", v)
    have = [v for v in have if v not in done]
    need = target - len(have)
    print(f"estoque: {len(have)} vídeos; faltam {max(0, need)}")
    if need <= 0:
        return
    used = hist + [{"source_id": v} for v in have] + [{"source_id": v} for v in tri]
    # uma busca só, sem filtro de emissora; depois separa: fontes de quem filmou (estoque normal) e, durante o teste,
    # até 3 fontes de TV aprovadas para o controle v1 (1 post por dia)
    C.NO_CID, C.MIN_VIEWS = False, C.MIN_VIEWS_NO_CID
    allc = discover.candidates(used, all_queries=need > 8, per=30 if need > 8 else None)
    C.NO_CID = True
    media = [c for c in allc if C.is_media(c.get("channel") or "")]
    cands = [c for c in allc if not C.is_media(c.get("channel") or "")]
    if C.test_active():
        v1_ok = sum(1 for v in have if tri.get(v, {}).get("pool") == "v1" and tri[v].get("ok"))
        v1_new = sum(1 for v in have if v not in tri)  # ainda sem julgar: pode ser de TV
        want = max(0, 3 - v1_ok - min(v1_new, 1))
        pick = [c for c in sorted(media, key=lambda c: -c["views"]) if c["views"] >= 1_000_000][:want]
        cands = pick + cands
        print(f"controle v1: {v1_ok} aprovados, baixando {len(pick)} de TV")
    print(f"{len(cands)} candidatos novos")
    # 25/12: 60 downloads seguidos fizeram o YouTube pedir login ("confirm you're not a bot") neste Mac.
    # Não contornamos (sem cookies/proxy): no máximo 15 por reposição, e paramos no primeiro aviso.
    need = min(need, int(os.environ.get("KC_FILL_MAX", "15")))
    with tempfile.TemporaryDirectory() as wd:
        for c in cands:
            if need <= 0:
                break
            try:
                mp4, js = _download(c["id"], wd)
                if os.path.getsize(mp4) > 1_900_000_000:
                    continue
                gh("release", "upload", TAG, mp4, js, "--clobber")
                need -= 1
                print(f"+ {c['id']} | {c['views']:,} views | {c['title'][:70]}", flush=True)
            except Exception as e:
                print(f"x {c['id']}: {str(e)[:150]}", flush=True)
                if "not a bot" in str(e) or "--cookies" in str(e):
                    print("YouTube pediu login: paro e tento na próxima reposição", flush=True)
                    break
            for f in os.listdir(wd):
                os.remove(os.path.join(wd, f))
    # desde 26/12 a triagem roda no próprio Mac (GitHub Actions parado por cobrança)
    sh = os.path.expanduser("~/Library/Application Support/kindness-caught/rodar_local.sh")
    if os.path.exists(sh):
        subprocess.Popen(["/bin/zsh", sh, "triagem"], stdout=open(os.path.expanduser("~/Library/Logs/kindness-triagem.log"), "a"),
                         stderr=subprocess.STDOUT, start_new_session=True)
        print("triagem disparada no Mac")
    else:
        r = subprocess.run(["gh", "workflow", "run", "triagem.yml", "-R", REPO], capture_output=True, text=True)
        print("triagem disparada" if r.returncode == 0 else f"triagem não disparou: {r.stderr[-200:]}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "fill"
    if cmd == "fill":
        fill()
    elif cmd == "list":
        for v in items():
            print(v)
