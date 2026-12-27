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


# 26/12: o GitHub (que tem as chaves) não enxerga o estoque privado. O Mac entrega um pacote CRIPTOGRAFADO
# (release "entrega" do repositório público, apagado no fim da rodada) e a rodada lê dele: KC_PACOTE_DIR.
PACOTE = os.environ.get("KC_PACOTE_DIR")
COFRE = os.path.expanduser("~/Library/Application Support/kindness-caught/cofre.key")


def ensure_release():
    if gh("release", "view", TAG, check=False).returncode:
        gh("release", "create", TAG, "--title", "Estoque de vídeos-fonte", "--prerelease",
           "--notes", "Vídeos baixados pelo Mac, consumidos pelas rodadas do GitHub. Não editar à mão.")


def items():
    """Vídeos completos no estoque, do mais antigo para o mais novo."""
    if PACOTE:
        return json.load(open(os.path.join(PACOTE, "ordem.json")))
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
    if PACOTE:
        import shutil
        shutil.copy(os.path.join(PACOTE, f"{vid}.mp4"), os.path.join(wd, "src.mp4"))
        return os.path.join(wd, "src.mp4"), json.load(open(os.path.join(PACOTE, f"{vid}.json")))
    gh("release", "download", TAG, "-p", f"{vid}.mp4", "-p", f"{vid}.json", "-D", wd, "--clobber")
    os.replace(os.path.join(wd, f"{vid}.mp4"), os.path.join(wd, "src.mp4"))
    return os.path.join(wd, "src.mp4"), json.load(open(os.path.join(wd, f"{vid}.json")))


def save_output(paths, keep=24):
    """Guarda o vídeo final (e a ficha) no Release "saida", mantendo só os últimos `keep` arquivos."""
    tag = "saida"
    if PACOTE:
        return  # vídeo final já vai para o YouTube; o repositório público não guarda cópia
    if gh("release", "view", tag, check=False).returncode:
        gh("release", "create", tag, "--title", "Vídeos montados", "--prerelease",
           "--notes", "Cada rodada guarda aqui o vídeo final, a folha de quadros e o texto do post.")
    gh("release", "upload", tag, *paths, "--clobber")
    j = json.loads(gh("release", "view", tag, "--json", "assets").stdout)
    old = sorted(j["assets"], key=lambda a: a.get("createdAt", ""))[:-keep]
    for a in old:
        gh("release", "delete-asset", tag, a["name"], "-y", check=False)


def remove(vid):
    if PACOTE:
        return  # o Mac tira do estoque na próxima reposição (usados e recusados ficam no histórico/triagem)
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
    if not os.path.exists(os.path.expanduser("~/Library/Application Support/kindness-caught/chaves.env")):
        entregar("triagem")  # sem chaves no Mac: o GitHub julga, com o pacote criptografado
    elif os.path.exists(sh):
        subprocess.Popen(["/bin/zsh", sh, "triagem"], stdout=open(os.path.expanduser("~/Library/Logs/kindness-triagem.log"), "a"),
                         stderr=subprocess.STDOUT, start_new_session=True)
        print("triagem disparada no Mac")
    else:
        r = subprocess.run(["gh", "workflow", "run", "triagem.yml", "-R", REPO], capture_output=True, text=True)
        print("triagem disparada" if r.returncode == 0 else f"triagem não disparou: {r.stderr[-200:]}")




def entregar(kind="post", n=None):
    """Roda no Mac: separa vídeos do estoque privado, criptografa e dispara a rodada no GitHub."""
    import datetime as dt, secrets, shutil, tarfile
    hist = json.loads(gh("api", f"repos/{REPO}/contents/state/history.json", "-H", "Accept: application/vnd.github.raw").stdout or "[]")
    tri = json.loads(gh("api", f"repos/{REPO}/contents/state/triagem.json", "-H", "Accept: application/vnd.github.raw",
                        check=False).stdout or "{}")
    tri = tri if isinstance(tri, dict) and "message" not in tri else {}
    done = {h["source_id"] for h in hist} | {v for v, x in tri.items() if not x.get("ok")}
    have = [v for v in items() if v not in done]
    if kind == "post":
        posts = [h["at"] for h in hist if (h.get("youtube") or h.get("facebook")) and not h.get("avulso")]  # teste avulso não trava a programação
        if posts and dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(max(posts)) < dt.timedelta(minutes=150):
            print("último post há menos de 2h30: pulando este horário"); return
        ok = [v for v in have if tri.get(v, {}).get("ok")]
        v1 = [v for v in ok if tri[v].get("pool") == "v1"][:2]
        rest = sorted([v for v in ok if tri[v].get("pool") != "v1"], key=lambda v: -C.story_score(tri[v].get("title") or ""))[:n or 4]
        pick = v1 + rest + ([v for v in have if v not in tri][:2] if len(rest) < 2 else [])
        wf = "post.yml"
    else:
        pick = [v for v in have if v not in tri][:n or 8]
        wf = "triagem.yml"
    if not pick:
        print("nada para entregar"); return
    if not os.path.exists(COFRE):
        os.makedirs(os.path.dirname(COFRE), exist_ok=True)
        fd = os.open(COFRE, os.O_WRONLY | os.O_CREAT, 0o600)
        os.write(fd, secrets.token_urlsafe(48).encode()); os.close(fd)
        subprocess.run(["gh", "secret", "set", "KC_COFRE", "-R", REPO], stdin=open(COFRE), check=True, capture_output=True)
        print("cofre criado")
    tmp = tempfile.mkdtemp(prefix="kc-entrega-")
    try:
        d = os.path.join(tmp, "p"); os.makedirs(d)
        for v in pick:
            subprocess.run(["gh", "release", "download", TAG, "-R", ASSETS, "-D", d, "--clobber", f"--pattern={v}.mp4", f"--pattern={v}.json"],
                               check=True, capture_output=True)
        json.dump(pick, open(os.path.join(d, "ordem.json"), "w"))
        tar = os.path.join(tmp, "p.tar")
        with tarfile.open(tar, "w") as t:
            t.add(d, arcname="p")
        nome = f"pacote-{kind}-{dt.datetime.now(dt.timezone.utc):%Y%m%d%H%M%S}.bin"
        out = os.path.join(tmp, nome)
        subprocess.run(["/usr/bin/openssl", "enc", "-aes-256-cbc", "-md", "sha256", "-pbkdf2", "-iter", "100000", "-salt", "-in", tar, "-out", out,
                        "-pass", f"file:{COFRE}"], check=True)
        if subprocess.run(["gh", "release", "view", "entrega", "-R", REPO], capture_output=True).returncode:
            subprocess.run(["gh", "release", "create", "entrega", "-R", REPO, "--prerelease", "--title", "Entregas",
                            "--notes", "Pacotes criptografados e temporários: cada rodada apaga o seu."], check=True, capture_output=True)
        subprocess.run(["gh", "release", "upload", "entrega", out, "-R", REPO, "--clobber"], check=True, capture_output=True)
        subprocess.run(["gh", "workflow", "run", wf, "-R", REPO, "-f", f"pacote={nome}"], check=True, capture_output=True)
        print(f"entregue {nome}: {len(pick)} vídeos -> {wf}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "fill"
    if cmd == "fill":
        fill()
    elif cmd == "entregar":
        entregar(sys.argv[2] if len(sys.argv) > 2 else "post")
    elif cmd == "list":
        for v in items():
            print(v)
