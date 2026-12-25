ROLL=bscs00081
LAB_CARD=enp0s8

LAB=$((10#${ROLL: -2}))
WEB_NAME=${ROLL,,}-web
API_NAME=${ROLL,,}-api
WEB_IP=192.168.$LAB.10
API_IP=192.168.$LAB.20

fill() {
  sed -e "s/WEB_NAME/$WEB_NAME/g" -e "s/API_NAME/$API_NAME/g" \
      -e "s/WEB_IP/$WEB_IP/g" -e "s/API_IP/$API_IP/g" -e "s/LAB_CARD/$LAB_CARD/g" "$1"
}

set_name() {
  sudo hostnamectl set-hostname "$1"
  sudo sed -i '/^127.0.1.1/d' /etc/hosts
  echo "127.0.1.1 $1" | sudo tee -a /etc/hosts > /dev/null
  if [ -d /etc/cloud/cloud.cfg.d ]; then
    echo "preserve_hostname: true" | sudo tee /etc/cloud/cloud.cfg.d/99-name.cfg > /dev/null
  fi
}

get_packages() {
  sudo apt-get update
  sudo DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=-1 install -y "$@"
}
