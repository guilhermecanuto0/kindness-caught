#!/bin/zsh
# Reserva do agendamento: o cron do GitHub às vezes não dispara.
# Roda no Mac ~20 min depois de cada horário; se nenhuma rodada começou nos últimos 50 min, dispara uma.
REPO=guilhermecanuto0/kindness-caught
ULT=$(gh run list -R $REPO --workflow post.yml --limit 1 --json createdAt -q '.[0].createdAt')
AGORA=$(date -u +%s)
ULT_S=$(date -j -u -f "%Y-%m-%dT%H:%M:%SZ" "$ULT" +%s 2>/dev/null || echo 0)
if (( AGORA - ULT_S > 3000 )); then
  echo "$(date '+%d/%m %H:%M') sem rodada desde $ULT: disparando"
  gh workflow run post.yml -R $REPO -f dry=false
else
  echo "$(date '+%d/%m %H:%M') rodada recente ($ULT): nada a fazer"
fi
