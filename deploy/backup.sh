#!/bin/sh
# Резервное копирование базы данных помощника. Запуск по расписанию (cron), например ежедневно в 03:30:
#   30 3 * * * /opt/pis-assistant/deploy/backup.sh
set -e
cd "$(dirname "$0")/.."
mkdir -p backups
docker compose exec -T db pg_dump -U pis -d pis -Fc > "backups/pis_$(date +%Y%m%d_%H%M).dump"
find backups -name 'pis_*.dump' -mtime +14 -delete   # копии хранятся 14 дней
