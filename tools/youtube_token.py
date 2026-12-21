"""Gera o YT_REFRESH_TOKEN (rode uma vez, no seu computador).

Uso:  python3 tools/youtube_token.py CLIENT_ID CLIENT_SECRET
Abre o navegador; entre com a conta do canal Kindness Caught e autorize.
No fim, o refresh token aparece no terminal: cole-o no secret YT_REFRESH_TOKEN do GitHub.
"""
import http.server, sys, threading, urllib.parse, webbrowser, requests

cid, secret = sys.argv[1], sys.argv[2]
PORT = 8765
redirect = f"http://127.0.0.1:{PORT}/"
code = {}

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        code["v"] = (q.get("code") or [None])[0]
        self.send_response(200); self.end_headers()
        self.wfile.write("Pronto, pode fechar esta aba e voltar ao terminal.".encode())
    def log_message(self, *a): pass

srv = http.server.HTTPServer(("127.0.0.1", PORT), H)
threading.Thread(target=srv.handle_request, daemon=True).start()
url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": cid, "redirect_uri": redirect, "response_type": "code",
    "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly",
    "access_type": "offline", "prompt": "consent"})
print("Abrindo:", url)
webbrowser.open(url)
while "v" not in code:
    pass
r = requests.post("https://oauth2.googleapis.com/token", data={
    "code": code["v"], "client_id": cid, "client_secret": secret, "redirect_uri": redirect,
    "grant_type": "authorization_code"}).json()
if "refresh_token" not in r:
    sys.exit(f"Falhou: {r}")
print("\nYT_REFRESH_TOKEN =\n" + r["refresh_token"])
