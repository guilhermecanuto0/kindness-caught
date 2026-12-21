# Kindness Caught

Shorts automáticos de histórias reais em inglês: um vídeo viral real (mais de 1 milhão de views), narração contando a história e legendas grandes. Ele posta sozinho no **YouTube (@kindnesscaughttv)** e na **Página do Facebook Kindness Caught**, 4 vezes por dia. O GitHub faz o trabalho pesado; o Mac só repõe o estoque de vídeos-fonte uma vez por dia (o agendamento está em [`tools/com.kindnesscaught.estoque.plist`](tools/com.kindnesscaught.estoque.plist), com log em `~/Library/Logs/kindness-estoque.log`).

## Como funciona (cada rodada)

0. **Estoque** ([`kc/stock.py`](kc/stock.py)): o YouTube não deixa servidores de nuvem baixarem vídeos, então **o Mac baixa uma vez por dia** (`python3 -m kc.stock fill`, agendado no launchd) até ter 16 vídeos guardados no Release `estoque` do repositório. Cada rodada do GitHub consome 1 vídeo. Com o Mac desligado, o estoque dura uns 3 a 4 dias.
1. **Busca** ([`kc/discover.py`](kc/discover.py), roda no Mac): pesquisa no YouTube por temas de gentileza, resgate e surpresa. Só passam vídeos com **mais de 1 milhão de views**, entre 15 s e 10 min, que ainda não foram usados. Compilações, pegadinhas e esquetes encenadas (Dhar Mann etc.) ficam de fora já pelo título.
2. **Roteiro** ([`kc/writer.py`](kc/writer.py)): o Gemini assiste ao vídeo inteiro, com imagem e áudio, e lê a descrição original. Ele recusa o vídeo se for encenado, uma compilação, se tiver violência, ou se mostrar pouco do momento real. Se o vídeo for aprovado, ele escreve 6 a 9 falas **só com fatos do vídeo e da descrição**, escolhe o trecho de vídeo de cada fala, recorta fora as tarjas, logos e legendas antigas, e escreve o título e o crédito.
3. **Montagem** ([`kc/render.py`](kc/render.py)): a voz vem do edge-tts (e, se ele cair, do Gemini TTS). As legendas vão em blocos de 2 a 3 palavras, e o vídeo sai em 1080×1920 com fundo desfocado. O resultado fica de 35 a 60 s.
4. **Publicação** ([`kc/publish.py`](kc/publish.py)): sobe no YouTube Shorts e no Reels da Página, com o crédito do autor original na descrição.
5. **Histórico** ([`state/history.json`](state/history.json)): guarda o que foi postado ou recusado, para nunca repetir.

O vídeo de cada rodada também fica salvo por 14 dias nos *Artifacts* da execução, no Actions.

## Horários

O [workflow](.github/workflows/post.yml) roda às **07:30, 12:00, 16:30 e 20:00 de Nova York** (09:30, 14:00, 18:30 e 22:00 de Brasília, no horário de verão dos EUA a diferença muda em 1 h). Esses são os picos de Shorts e Reels para o público dos EUA.

O agendador do GitHub pode atrasar até uns 30 min. Se precisar do minuto exato, dá para chamar o workflow de fora pelo cron-job.org, como no toque-de-primeira.

## Segredos (Settings → Secrets and variables → Actions)

| Nome | O que é |
|---|---|
| `GEMINI_API_KEY` | Chave do Google AI Studio. **Obrigatória.** |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET` | Cliente OAuth do Google Cloud (tipo "App para computador"), com a YouTube Data API v3 ativada. |
| `YT_REFRESH_TOKEN` | Gerado uma vez com `python3 tools/youtube_token.py CLIENT_ID CLIENT_SECRET`, entrando com a conta do canal. |
| `FB_PAGE_ID` | ID da Página: `61597857991706`. |
| `FB_PAGE_TOKEN` | Token de Página de longa duração, com `pages_manage_posts`, `pages_read_engagement` e `pages_show_list`. |

Sem os segredos do YouTube ou do Facebook, a rodada monta o vídeo e pula aquela plataforma.

Variável opcional: `YT_PRIVACY` (`public`, `unlisted` ou `private`).

## Atenção

- **Auditoria da API do YouTube:** projetos novos do Google Cloud sobem vídeos travados como *privados*, até passar na [auditoria de API](https://support.google.com/youtube/contact/yt_api_form). Peça a auditoria logo no começo.
- **Direitos autorais:** os vídeos são de terceiros. O crédito ajuda, mas não impede reclamações (Content ID e avisos). Atenda pedidos de remoção rápido e fique de olho nos avisos do YouTube Studio: com 3 avisos, o canal é apagado.

## Rodar na mão

```bash
pip install -r requirements.txt      # mais ffmpeg instalado
export GEMINI_API_KEY=...
python3 -m kc.main --dry             # acha, escreve e monta, sem postar (o vídeo sai em out/)
python3 -m kc.main --dry --id VIDEO  # força um vídeo do YouTube
```

No GitHub: **Actions → Postar → Run workflow** (marque "Só montar" para testar).
