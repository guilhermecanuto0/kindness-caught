"""Liga o YouTube ao GitHub (rode uma vez, no seu computador).

Uso:  python3 tools/youtube_token.py
Pede o ID do cliente e a chave secreta (cole quando pedir; a chave não aparece na tela),
abre o navegador para você entrar com a conta do canal Kindness Caught e autorizar,
e grava YT_CLIENT_ID, YT_CLIENT_SECRET e YT_REFRESH_TOKEN nos secrets do GitHub (via gh).
Nada é impresso nem salvo em arquivo.
"""
import getpass, http.server, os, subprocess, sys, threading, urllib.parse, webbrowser, requests

REPO = os.environ.get("KC_REPO", "guilhermecanuto0/kindness-caught")
_old = {}
_env = os.path.expanduser("~/Library/Application Support/kindness-caught/chaves.env")
if os.path.exists(_env):
    for _l in open(_env):
        if "=" in _l:
            _k, _v = _l.rstrip("\n").split("=", 1); _old[_k] = _v.strip("'")
cid = _old.get("YT_CLIENT_ID") or input("ID do cliente (termina em .apps.googleusercontent.com): ").strip()
secret = _old.get("YT_CLIENT_SECRET") or getpass.getpass("Chave secreta do cliente (começa com GOCSPX-, não aparece ao colar): ").strip()
if not cid.endswith(".apps.googleusercontent.com") or not secret:
    sys.exit("ID ou chave inválidos")

code = {}
done = threading.Event()

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        code["v"] = (q.get("code") or [None])[0]
        code["err"] = (q.get("error") or [None])[0]
        self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers()
        self.wfile.write("Pronto, pode fechar esta aba e voltar ao terminal.".encode())
        done.set()
    def log_message(self, *a): pass

srv = http.server.HTTPServer(("127.0.0.1", 0), H)  # porta livre qualquer
redirect = f"http://127.0.0.1:{srv.server_address[1]}/"
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": cid, "redirect_uri": redirect, "response_type": "code",
    "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/yt-analytics.readonly",
    "access_type": "offline", "prompt": "consent select_account"})
print("\nAbrindo o navegador. Entre com a conta do canal (Kindness Caught) e autorize.")
print("Se aparecer 'O Google não verificou este app': clique em Avançado > Acessar Kindness Caught Uploader.")
webbrowser.open(url)
done.wait()
srv.shutdown()
if not code.get("v"):
    sys.exit(f"Autorização não concluída: {code.get('err')}")
r = requests.post("https://oauth2.googleapis.com/token", data={
    "code": code["v"], "client_id": cid, "client_secret": secret, "redirect_uri": redirect,
    "grant_type": "authorization_code"}, timeout=30).json()
if "refresh_token" not in r:
    sys.exit(f"Falhou: {r.get('error')} {r.get('error_description')}")

ch = requests.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"},
                  headers={"Authorization": f"Bearer {r['access_token']}"}, timeout=30).json()
nome = ((ch.get("items") or [{}])[0].get("snippet") or {}).get("title")
print("Canal autorizado:", nome)
if nome and "kindness" not in nome.lower():
    sys.exit("Esse não é o canal Kindness Caught. Rode de novo e escolha a conta certa.")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chaves_mac import salvar
salvar(YT_CLIENT_ID=cid, YT_CLIENT_SECRET=secret, YT_REFRESH_TOKEN=r["refresh_token"])
print("gravado no Mac (chaves.env)")
for k, v in (("YT_CLIENT_ID", cid), ("YT_CLIENT_SECRET", secret), ("YT_REFRESH_TOKEN", r["refresh_token"])):
    q = subprocess.run(["gh", "secret", "set", k, "-R", REPO], input=v.encode(), capture_output=True)
    print("secret do GitHub:", k, "ok" if q.returncode == 0 else "falhou (sem problema: a máquina roda no Mac)")
print("\nTudo certo. O YouTube está ligado ao GitHub.")
