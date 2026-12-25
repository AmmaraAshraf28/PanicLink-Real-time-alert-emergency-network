#!/bin/bash
set -e
cd "$(dirname "$0")"
source ../settings.sh
APP=/opt/paniclink

set_name "$API_NAME"

get_packages python3-venv postgresql

id paniclink > /dev/null 2>&1 || sudo useradd --system --home "$APP" --shell /usr/sbin/nologin paniclink
sudo mkdir -p "$APP"
sudo cp -r ../../backend ../../sockets ../../tests ../../requirements.txt "$APP"/

if ! sudo test -f "$APP/.env"; then
  DB_PASS=$(openssl rand -hex 16)
  JWT_SECRET=$(openssl rand -hex 32)
  INTERNAL_TOKEN=$(openssl rand -hex 32)
  FERNET_KEY=$(openssl rand -base64 32 | tr '+/' '-_')
  sudo tee "$APP/.env" > /dev/null <<END
DATABASE_URL=postgresql+psycopg2://paniclink:$DB_PASS@127.0.0.1:5432/paniclink
JWT_SECRET=$JWT_SECRET
FERNET_KEY=$FERNET_KEY
INTERNAL_TOKEN=$INTERNAL_TOKEN
COOKIE_SECURE=false
SERVER_IP=$API_IP
PROXY_IP=$WEB_IP
HUB_HOST=127.0.0.1
HUB_PORT=9000
END
fi
sudo sed -i -e "s/^SERVER_IP=.*/SERVER_IP=$API_IP/" -e "s/^PROXY_IP=.*/PROXY_IP=$WEB_IP/" "$APP/.env"
sudo chown -R paniclink:paniclink "$APP"
sudo chmod 600 "$APP/.env"

PG=$(ls -d /etc/postgresql/*/main | sort -V | tail -1)
sudo cp postgres.conf "$PG/conf.d/paniclink.conf"
sudo cp pg_hba.conf "$PG/pg_hba.conf"
sudo chown postgres:postgres "$PG/pg_hba.conf" "$PG/conf.d/paniclink.conf"
sudo chmod 640 "$PG/pg_hba.conf"
sudo systemctl enable postgresql
sudo systemctl restart postgresql

DB_PASS=$(sudo sed -n 's/^DATABASE_URL=.*paniclink:\(.*\)@.*/\1/p' "$APP/.env")
cd /tmp
sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='paniclink'" | grep -q 1 || sudo -u postgres createuser paniclink
sudo -u postgres psql -qc "ALTER USER paniclink WITH PASSWORD '$DB_PASS'"
sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='paniclink'" | grep -q 1 || sudo -u postgres createdb -O paniclink paniclink
cd - > /dev/null

sudo -u paniclink python3 -m venv "$APP/.venv"
sudo -u paniclink "$APP/.venv/bin/pip" install --no-cache-dir -q -r "$APP/requirements.txt"

fill paniclink-api.service | sudo tee /etc/systemd/system/paniclink-api.service > /dev/null
sudo cp paniclink-hub.service /etc/systemd/system/paniclink-hub.service
sudo systemctl daemon-reload
sudo systemctl enable paniclink-api paniclink-hub
sudo systemctl restart paniclink-api paniclink-hub

echo "VM2 is ready. Test it from VM1: curl http://api.lab.local:8000/api/v1/health"
