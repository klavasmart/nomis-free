#!/usr/bin/env bash
# check_dependencies.sh
# Проверка сторонних файлов проекта Nomis

# Файл со списком: формат name,path,status
FILES_LIST="file_list.txt"

echo "Nomis dependencies check — report"
echo "Checked at: $(date -u +"%Y-%m-%dT%H:%M:%SZ")"
echo "----------------------------------------"

while IFS=, read -r name path expected_status; do
    if [ -f "$path" ] || [ -d "$path" ]; then
        if [ "$expected_status" = "нерабочий" ]; then
            echo "$name ($path) : FOUND but marked as НЕРАБОЧИЙ"
        else
            echo "$name ($path) : OK"
        fi
    else
        echo "$name ($path) : MISSING"
    fi
done < "$FILES_LIST"
