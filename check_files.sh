#!/usr/bin/env bash

CSV="/root/nomis_project/system_status.csv"
TMP="/tmp/system_status_tmp.csv"

# Сначала сохраним заголовок
head -n 1 "$CSV" > "$TMP"

# Пройдемся по каждой строке
tail -n +2 "$CSV" | while IFS=, read -r name path status
do
    status_real="заглушка"

    if [ -f "$path" ]; then
        ext="${path##*.}"
        content=$(cat "$path" | tr -d '[:space:]')

        if [ -n "$content" ]; then
            case "$ext" in
                py)
                    if grep -qvE '^(#|pass)$' "$path"; then
                        status_real="рабочий"
                    fi
                    ;;
                sh)
                    if grep -qvE '^#' "$path"; then
                        status_real="рабочий"
                    fi
                    ;;
                json|yaml|yml)
                    if [ "$content" != "{}" ] && [ "$content" != "[]" ]; then
                        status_real="рабочий"
                    fi
                    ;;
                *)
                    status_real="рабочий"
                    ;;
            esac
        fi
    fi

    echo "$name,$path,$status_real" >> "$TMP"
done

mv "$TMP" "$CSV"
echo "CSV обновлён с реальными статусами файлов."
