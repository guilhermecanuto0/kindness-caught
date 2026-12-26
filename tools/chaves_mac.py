"""Grava as chaves do Kindness Caught no Mac (rode uma vez no Terminal: python3 tools/chaves_mac.py).
Pede a chave do Gemini (não aparece ao colar) e depois liga o YouTube (abre o navegador).
Tudo vai para ~/Library/Application Support/kindness-caught/chaves.env, que só o seu usuário lê. Nada é impresso."""
import getpass, os, subprocess, sys

APP = os.path.expanduser("~/Library/Application Support/kindness-caught")
ENV = os.path.join(APP, "chaves.env")


def salvar(**kv):
    os.makedirs(APP, exist_ok=True)
    d = {}
    if os.path.exists(ENV):
        for l in open(ENV):
            if "=" in l:
                k, v = l.rstrip("\n").split("=", 1); d[k] = v
    d.update(kv)
    fd = os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("".join(f"{k}='{v}'\n" for k, v in d.items()))
    os.chmod(ENV, 0o600)


if __name__ == "__main__":
    g = getpass.getpass("Chave do Gemini (Google AI Studio; não aparece ao colar; Enter para pular): ").strip()
    if g:
        salvar(GEMINI_API_KEY=g); print("Gemini gravado.")
    if input("Ligar o YouTube agora? (s/n) ").strip().lower().startswith("s"):
        sys.exit(subprocess.call([sys.executable, os.path.join(os.path.dirname(__file__), "youtube_token.py")]))
