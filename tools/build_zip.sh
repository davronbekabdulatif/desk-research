#!/bin/zsh
# Собирает dist/desk-research-lite.zip для загрузки в claude.ai и Claude Desktop.
# В архиве папка desk-research-lite/ с SKILL.md внутри. Полная версия ставится плагином Claude Code.
set -e
cd "$(dirname "$0")/.."
mkdir -p dist
rm -f dist/desk-research-lite.zip
(cd chat && zip -qr ../dist/desk-research-lite.zip desk-research-lite -x '*.DS_Store')
echo "Готово: dist/desk-research-lite.zip"
unzip -l dist/desk-research-lite.zip | tail -n +4 | sed '$d' | sed '$d'
