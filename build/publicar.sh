#!/usr/bin/env bash
# Publica o PCM SOMENTE se o roteiro de testes passar.
# Uso: bash build/publicar.sh "mensagem do commit"
set -e
cd "$(dirname "$0")/.."
MSG="${1:-Atualização do PCM}"
echo "1/4 · Montando a versão (dist/)…";            python3 build/construir.py >/dev/null
echo "2/4 · Rodando o roteiro de testes…";           python3 build/testes/testar.py || { echo; echo "❌ Testes falharam. NADA foi publicado."; exit 1; }
echo "3/4 · Conferindo versão em config.js e sw.js…"
V1=$(grep -o "VERSAO: '[^']*'" v2/config.js | cut -d"'" -f2); V2=$(grep -o "pcm2-gassen-v[0-9.]*" v2/sw.js | sed 's/pcm2-gassen-v//')
[ "$V1" = "$V2" ] || { echo "❌ Versão diferente em config.js ($V1) e sw.js ($V2). NADA foi publicado."; exit 1; }
git diff --quiet HEAD -- v2/config.js 2>/dev/null && git log -1 --format=%s | grep -q "$V1" && { echo "❌ A versão $V1 já foi publicada: aumente o número antes. NADA foi publicado."; exit 1; }
echo "4/4 · Enviando ($V1)…"
git add -A && git commit -qm "PCM $V1: $MSG" && git push -q origin main
echo "✅ PCM $V1 publicado. Aguarde ~2 min para o Cloudflare e o GitHub Pages atualizarem."
