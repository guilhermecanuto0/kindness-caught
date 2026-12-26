#!/bin/zsh
# Roda o Kindness Caught no Mac (desde 26/12 o GitHub Actions parou por cobrança).
# Uso: rodar_local.sh post | triagem
# Chaves em ~/Library/Application Support/kindness-caught/chaves.env (só o dono lê; gravadas por tools/chaves_mac.py).
MODO=${1:-post}
REPO_DIR="$HOME/Documents/UGC/kindness-caught"
APP="$HOME/Library/Application Support/kindness-caught"
PY=/Library/Frameworks/Python.framework/Versions/3.14/bin/python3
export PATH=/opt/homebrew/bin:/Library/Frameworks/Python.framework/Versions/3.14/bin:/usr/bin:/bin:/usr/sbin:/sbin
TRAVA="$APP/trava-$MODO"
echo "\n===== $(date '+%d/%m %H:%M') $MODO"
if ! mkdir "$TRAVA" 2>/dev/null; then
  if [[ -n $(find "$TRAVA" -maxdepth 0 -mmin +120) ]]; then rm -rf "$TRAVA"; mkdir "$TRAVA"; else echo "já está rodando"; exit 0; fi
fi
trap 'rm -rf "$TRAVA"' EXIT
if [[ $MODO == entregar && ! -f "$APP/chaves.env" ]]; then
  # sem chaves no Mac: entrega pacote criptografado e o GitHub gera e posta
  cd "$REPO_DIR" && git pull -q --rebase --autostash; $PY -m kc.stock entregar post; exit $?
fi
[[ $MODO == entregar ]] && MODO=post
[[ -f "$APP/chaves.env" ]] || { echo "sem chaves: rode python3 tools/chaves_mac.py"; exit 1; }
set -a; source "$APP/chaves.env"; set +a
export YT_PRIVACY=${YT_PRIVACY:-public}
cd "$REPO_DIR" || exit 1
git pull -q --rebase --autostash
salvar() {
  git add state/*.json 2>/dev/null
  git diff --cached --quiet || { git -c user.name=kindness-bot -c user.email=actions@users.noreply.github.com commit -qm "$1: $(date -u +%F_%H%M)" && git pull -q --rebase && git push -q; }
}
if [[ $MODO == post ]]; then
  GITHUB_EVENT_NAME=schedule $PY -m kc.main; RC=$?
  $PY -m kc.metrics
  salvar "histórico"
  rm -rf work/*
  exit $RC
elif [[ $MODO == triagem ]]; then
  $PY -m kc.triage; RC=$?
  salvar "triagem"
  rm -rf work/*
  exit $RC
fi
