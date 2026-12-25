"""Triagem do estoque (roda no GitHub, que tem a chave do Gemini): julga cada vídeo novo do estoque assim que o Mac
baixa, para o estoque contar só vídeos aprovados. Recusado sai do estoque na hora.
Grava em state/triagem.json: {id: {"ok": bool, "reason": str, "at": iso}}. Não mexe no history.json (é do post.yml)."""
import datetime as dt, json, os, shutil, sys
from . import config as C, stock, writer, render
from .main import get_source, load_history

PATH = os.path.join(C.ROOT, "state", "triagem.json")


def load():
    return json.load(open(PATH)) if os.path.exists(PATH) else {}


def save(t):
    json.dump(t, open(PATH, "w"), indent=0, ensure_ascii=False)


def run(limit=40):
    t = load()
    done = {h["source_id"] for h in load_history()}
    todo = [v for v in stock.items() if v not in t and v not in done][:limit]
    print(f"{len(todo)} vídeos para julgar")
    for vid in todo:
        wd = os.path.join(C.WORK, vid)
        meta, pool = {}, "nocid"
        now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
        try:
            src, proxy, meta = get_source(vid, wd)
            media = C.is_media(meta.get("channel") or meta.get("uploader") or "")
            if C.is_big(meta.get("channel") or meta.get("uploader") or "", meta.get("title") or ""):
                ok, why = False, "criador grande ou marca (Content ID)"
            elif media and not C.test_active():
                ok, why = False, "fonte com Content ID"
            else:
                # fonte de TV vira estoque do controle v1 (julgada com as regras do v1); o resto, regras do v2/v3
                pool = "v1" if media else "nocid"
                C.VARIANT, C.NO_CID = ("v1", False) if media else ("v2", True)
                plan = writer.write(proxy, meta)
                ok, why = writer.validate(plan, meta.get("duration") or render.probe(src)[2])
                why = str(why if not ok else (plan.get("reason") or "ok"))
        except Exception as e:
            if "Gemini indisponível" in str(e):
                print("Gemini sem cota: paro aqui"); break
            print("⚠", vid, "erro, fica para a próxima:", str(e)[:120], flush=True)
            continue  # erro de leitura não é recusa: o vídeo continua no estoque
        finally:
            shutil.rmtree(wd, ignore_errors=True)
        t[vid] = {"ok": ok, "reason": why[:200], "at": now, "title": (meta or {}).get("title"), "pool": pool}
        print(("✔" if ok else "✘"), vid, why[:120], flush=True)
        if not ok:
            stock.remove(vid)
        save(t)
    have = set(stock.items())
    print(f"aprovados no estoque: {sum(1 for v in have if t.get(v, {}).get('ok'))} | sem julgar: {sum(1 for v in have if v not in t)}")


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 40)
