#!/bin/bash
set -e
cd ~/ColdChain_Final
source ~/.virtualenvs/coldchain/bin/activate
git pull
pip install -q -r requirements.txt
python manage.py migrate --noinput
python manage.py collectstatic --noinput
touch /var/www/meryemammari_pythonanywhere_com_wsgi.py
echo 'Site mis a jour'
