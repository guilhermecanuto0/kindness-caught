"""Post avulso de um vídeo já pronto (ex.: teste 100% original).
O pacote (KC_PACOTE_DIR) traz avulso.json {title, description, tags, variant, source_id} + o .mp4 indicado em "file"."""
import datetime as dt, json, os
from . import publish
from .main import load_history, save_history


def run():
    d = os.environ["KC_PACOTE_DIR"]
    cfg = json.load(open(os.path.join(d, "avulso.json")))
    path = os.path.join(d, cfg["file"])
    rec = {"variant": cfg.get("variant", "orig"), "source_id": cfg.get("source_id", "orig-" + cfg["file"]),
           "title": cfg["title"], "at": dt.datetime.now(dt.timezone.utc).isoformat(), "file": cfg["file"], "avulso": True}
    try:
        rec["youtube"] = publish.youtube(path, cfg["title"], cfg["description"], cfg.get("tags", []))
        print("YouTube:", rec["youtube"]["url"])
    except Exception as e:
        rec["youtube_error"] = str(e)[:500]; print("YouTube falhou:", e)
    h = load_history(); h.append(rec); save_history(h)
    if "youtube" not in rec:
        raise SystemExit(1)


if __name__ == "__main__":
    run()
