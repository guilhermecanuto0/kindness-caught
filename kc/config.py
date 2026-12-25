"""Configuração do Kindness Caught."""
import os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work")
STATE = os.path.join(ROOT, "state", "history.json")
FONT = os.path.join(ROOT, "fonts", "Montserrat-ExtraBold.ttf")

# Busca: vídeos reais, curtos, com estrutura viral comprovada (views altas).
QUERIES = [
    "stranger helps elderly man caught on camera",
    "act of kindness caught on camera",
    "good samaritan caught on camera",
    "firefighter rescue animal caught on camera",
    "police officer kindness bodycam",
    "doorbell camera kindness delivery driver",
    "teacher surprises student emotional",
    "soldier surprise homecoming family",
    "dog reunited with owner emotional",
    "homeless man kindness stranger",
    "kid gives to homeless viral",
    "strangers help disabled person",
    "waitress kindness customer viral",
    "bus driver helps passenger caught on camera",
    "neighbor helps elderly neighbor viral",
    "heartwarming moment caught on camera",
    "faith in humanity restored video",
    "rescue caught on camera hero",
    "surprise gift emotional reaction viral",
    "ring camera kindness neighbor",
    "my doorbell camera caught delivery driver",
    "caught on my dashcam stranger helped",
    "filmed my dad surprise reaction",
    "surprised my mom with",
    "my son surprised",
    "stranger paid for my",
    "dashcam good samaritan helps",
    "bodycam officer helps family",
    "security camera kindness stranger",
]
SEARCH_PER_QUERY = 15
MIN_VIEWS = 1_000_000          # estrutura viral comprovada
MIN_VIEWS_NO_CID = 300_000     # vídeo de quem filmou raramente passa de 1M; 300k ainda é viral comprovado
MIN_DUR, MAX_DUR = 15, 600     # segundos do vídeo original
QUERIES_PER_RUN = 6

# Teste A/B iniciado em 23/12 (usuário: "aplica os dois pra período de teste", análise em 48h).
# v1 = narração sobre o vídeo; v2 = fontes sem Content ID + roteiro mais transformado (gancho e fecho do canal).
# 25/12: v2 derrubou o alcance (gancho genérico?). Agora alterna a cada post, as duas com fontes sem Content ID:
# v2 = gancho/fecho na voz do canal; v3 = gancho antigo, que descreve a cena. Separa o efeito do gancho do efeito da fonte.
# 25/12 (usuário: "inclui o controle v1"): até o fim do teste, 1 post por dia é v1 de controle (fonte de TV + gancho
# antigo), para saber se a queda é da fonte ou do canal inteiro. As fontes de TV ficam num estoque à parte (pool "v1").
TEST_UNTIL = "2026-12-27T13:00:00+00:00"


def test_active():
    import datetime as _d
    return _d.datetime.now(_d.timezone.utc) < _d.datetime.fromisoformat(TEST_UNTIL)


def _history():
    import json as _j
    try:
        return _j.load(open(os.path.join(ROOT, "state", "history.json")))
    except Exception:
        return []


def alternate_variant(h=None):
    h = _history() if h is None else h
    last = next((r.get("variant") for r in reversed(h) if r.get("youtube") and r.get("variant") in ("v2", "v3")), "v2")
    return "v3" if last == "v2" else "v2"


def _next_variant():
    import datetime as _d
    h = _history()
    if test_active():
        now = _d.datetime.now(_d.timezone.utc)
        recent_v1 = any(r.get("youtube") and r.get("variant") == "v1" and
                        now - _d.datetime.fromisoformat(r["at"]) < _d.timedelta(hours=20) for r in h)
        if not recent_v1:
            return "v1"
    return alternate_variant(h)


VARIANT = os.environ.get("KC_VARIANT") or _next_variant()
NO_CID = VARIANT in ("v2", "v3")  # filtro de emissoras/agências ligado (v1 = controle com fonte de TV)
# Canais que reivindicam (Content ID) ou licenciam vídeos virais: emissoras, jornais, programas de TV e agências.
MEDIA = re.compile(r"\bnews\b|\btv\b|television|inside edition|usa today|\babc\b|\bnbc\b|\bcbs\b|\bfox\b|\bcnn\b|\bbbc\b|"
                   r"\bsky\b|good morning america|today show|^today$|daily mail|the sun\b|guardian|telegraph|independent|people\b|"
                   r"buzzfeed|ladbible|unilad|storyful|jukin|viralhog|newsflare|rumble|caters|\bgma\b|steve harvey|ellen|"
                   r"kelly clarkson|tonight show|late show|the dodo|happily|\ba&e\b|x factor|got talent|\bitv\b|\babc\d+|what would you do|dodo", re.I)
CALLSIGN = re.compile(r"\b[KW][A-Z]{2,3}\b")  # emissoras locais dos EUA (KHOU, WCVB...), só em maiúsculas


def is_media(channel):
    return bool(channel) and bool(MEDIA.search(channel) or CALLSIGN.search(channel))

# Agenda (horário de Nova York): melhores janelas para Shorts/Reels nos EUA.
SLOTS_ET = ["07:30", "12:00", "16:30", "20:00"]

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")
VOICE = os.environ.get("KC_VOICE", "en-US-AndrewNeural")

W, H, FPS = 1080, 1920, 30
