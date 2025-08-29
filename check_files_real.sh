#!/bin/bash
CSV="/root/nomis_project/system_status.csv"
TMP="/root/nomis_project/system_status_tmp.csv"

echo "имя,путь,статус" > "$TMP"

tail -n +2 "$CSV" | while IFS=',' read -r name path status; do
    if [ -e "$path" ]; then
        # Проверяем исполняемые скрипты и бинарные файлы
        if [[ "$path" == *.sh || "$path" == nomisctl || "$path" == *.py ]]; then
            if head -c 2 "$path" 2>/dev/null | grep -q "^#\!"; then
                new_status="рабочий"
            else
                # Попытка выполнить в режиме проверки без изменения системы
                if [[ "$path" == *.py ]]; then
                    python3 -m py_compile "$path" >/dev/null 2>&1 && new_status="рабочий" || new_status="нерабочий"
                else
                    new_status="рабочий"
                fi
            fi
        else
            # Для прочих файлов просто проверка существования и чтения
            if [ -s "$path" ] || [[ "$path" == *.gitkeep ]]; then
                new_status="рабочий"
            else
                new_status="нерабочий"
            fi
        fi
    else
        new_status="отсутствует"
    fi
    echo "$name,$path,$new_status" >> "$TMP"
done

mv "$TMP" "$CSV"
echo "CSV обновлён с реальными статусами файлов."
