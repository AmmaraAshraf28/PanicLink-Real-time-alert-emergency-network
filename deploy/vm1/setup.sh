#!/bin/bash
set -e
cd "$(dirname "$0")"
source ../settings.sh

set_name "$WEB_NAME"
sudo sed -i '/api.lab.local/d' /etc/hosts
echo "$API_IP api.lab.local $API_NAME" | sudo tee -a /etc/hosts > /dev/null

get_packages nginx

sudo mkdir -p /var/www/app
sudo chown "$USER" /var/www/app

sudo cp nginx.conf /etc/nginx/sites-available/lab
sudo ln -sf /etc/nginx/sites-available/lab /etc/nginx/sites-enabled/lab
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl enable nginx
sudo systemctl restart nginx

echo "VM1 is ready. Now copy the frontend build from your laptop to $USER@$WEB_IP:/var/www/app/"
