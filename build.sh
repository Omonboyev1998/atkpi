#!/usr/bin/env bash
# Render (yoki boshqa server) uchun yig'ish skripti
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput

# Faoliyat turlari va 2026-2027 SHIR rejasi (bor bo'lsa qayta yozilmaydi)
python manage.py seed_shir --keep

# Birinchi administrator: DJANGO_SUPERUSER_USERNAME, DJANGO_SUPERUSER_PASSWORD va
# DJANGO_SUPERUSER_EMAIL berilgan bo'lsa va bunday foydalanuvchi hali yo'q bo'lsa yaratiladi.
# Telegram bot webhook'i (TELEGRAM_BOT_TOKEN berilgan bo'lsa)
if [ -n "${TELEGRAM_BOT_TOKEN:-}" ]; then
  python manage.py telegram_setup || echo "OGOHLANTIRISH: Telegram webhook o'rnatilmadi (sabab yuqorida)."
fi

# Xato bo'lsa (masalan, parol juda oddiy) deploy to'xtamaydi — sabab logda ko'rinadi.
if [ -n "${DJANGO_SUPERUSER_USERNAME:-}" ] && [ -n "${DJANGO_SUPERUSER_PASSWORD:-}" ]; then
  python manage.py ensure_admin || echo "OGOHLANTIRISH: administrator yaratilmadi (sabab yuqorida). Environment'dagi DJANGO_SUPERUSER_* qiymatlarini tekshirib, qayta deploy qiling."
fi
