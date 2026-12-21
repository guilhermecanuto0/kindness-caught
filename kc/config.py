"""Configuração do Kindness Caught."""
import os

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
    "people helping people compilation real",
]
SEARCH_PER_QUERY = 15
MIN_VIEWS = 1_000_000          # estrutura viral comprovada
MIN_DUR, MAX_DUR = 15, 600     # segundos do vídeo original
QUERIES_PER_RUN = 6

# Agenda (horário de Nova York): melhores janelas para Shorts/Reels nos EUA.
SLOTS_ET = ["07:30", "12:00", "16:30", "20:00"]

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
VOICE = os.environ.get("KC_VOICE", "en-US-AndrewNeural")

W, H, FPS = 1080, 1920, 30
