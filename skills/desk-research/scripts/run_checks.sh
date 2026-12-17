#!/bin/zsh
# Проверки скриптами одной командой и запись в журнал.
# Использование: zsh run_checks.sh "<папка 2. Исследование>" "<метка>" <файл или папка> [...]
# Запускает по переданным путям check_structure.py, check_numbers.py, check_quotes.py, check_support.py
# и check_forbidden.py (если есть список "Рабочие файлы/Запретные слова.md"), печатает вывод и дописывает его
# в "<папка>/Рабочие файлы/Проверка скриптами.md" под заголовком "## <дата время>, <метка>".
# Код выхода максимальный из кодов скриптов.
if [[ $# -lt 3 ]]; then
  echo "Использование: zsh run_checks.sh \"<папка 2. Исследование>\" \"<метка>\" <файл или папка> [...]"
  exit 2
fi
S=${0:A:h}; I=$1; label=$2; shift 2
if [[ ! -d "$I" ]]; then echo "Нет папки исследования: $I"; exit 2; fi
for p in "$@"; do [[ -e "$p" ]] || { echo "Нет файла или папки: $p"; exit 2; }; done
W="$I/Рабочие файлы"; mkdir -p "$W"; LOG="$W/Проверка скриптами.md"; L="$W/Запретные слова.md"
out=""; worst=0
run() {
  local name=$1; shift
  local r; r=$(python3 -I "$S/$name" "$@" 2>&1)
  local code=$?
  (( code > worst )) && worst=$code
  out+="$r"$'\n\n'
}
run check_structure.py "$I" "$@"
run check_numbers.py "$I" "$@"
run check_quotes.py "$I" "$@"
run check_support.py "$I" "$@"
if [[ -f "$L" ]]; then
  run check_forbidden.py "$L" "$@"
else
  out+="Запретные слова: списка \"Рабочие файлы/Запретные слова.md\" нет, проверка пропущена."$'\n\n'
fi
out+="Итог: код выхода $worst (0 без ошибок)."
print -r -- "$out"
{ [[ -s "$LOG" ]] && echo ""; echo "## $(date '+%d.%m.%Y %H:%M'), $label"; echo ""; echo "Файлы: ${(j:, :)@:t}"; echo ""; print -r -- "$out"; } >>"$LOG"
echo "Записано в журнал: $LOG"
exit $worst
