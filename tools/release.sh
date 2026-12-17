#!/bin/zsh
# Выпуск новой версии: версия берется из .claude-plugin/plugin.json, ZIP для чата
# собирается tools/build_zip.sh и прикладывается к релизу v<версия> на GitHub.
# Перед запуском: изменения закоммичены, версия в plugin.json поднята.
set -e
cd "$(dirname "$0")/.."
V=$(python3 -c "import json; print(json.load(open('.claude-plugin/plugin.json'))['version'])")
[[ -z "$(git status --porcelain)" ]] || { echo "Есть незакоммиченные изменения: сначала коммит."; exit 1; }
git rev-parse "v$V" >/dev/null 2>&1 && { echo "Версия $V уже выпущена: поднимите version в plugin.json."; exit 1; }
zsh tools/build_zip.sh >/dev/null
git push -q
gh release create "v$V" dist/*.zip --title "$(basename "$PWD") $V" --notes "${1:-Версия $V.}"
git fetch -q --tags
echo "Выпущено: v$V"
