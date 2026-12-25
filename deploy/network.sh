#!/bin/bash
set -e
cd "$(dirname "$0")"
source settings.sh

if [ "$1" != vm1 ] && [ "$1" != vm2 ]; then
  echo "Use: bash network.sh vm1   or   bash network.sh vm2"
  exit 1
fi

fill "$1/netplan.yaml" | sudo tee /etc/netplan/90-lab.yaml > /dev/null
sudo chmod 600 /etc/netplan/90-lab.yaml
sudo netplan apply
ip -br addr
