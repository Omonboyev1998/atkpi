#!/usr/bin/env bash
# Render (yoki boshqa server) uchun yig'ish skripti
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
# Faoliyat turlari va 2026-2027 SHIR rejasi (bor bo'lsa qayta yozilmaydi)
python manage.py seed_shir --keep
