#!/bin/bash
# `lava` in the image: the folder of the house is /house.
#   lava module list|check|add|remove ...     the modules of the house, see docs/modules.md
#   lava new [TIME_ZONE [LATITUDE LONGITUDE [LANGUAGE]]] | lava user NAME USERNAME [guest|admin] | lava [serve] | lava version
set -eu; umask 077; L=/opt/lava
new() {
  $L/lava new /house "$@"
  # Inside a container it must listen to all: what is open outside is for `docker run -p` to say.
  sed -i 's/"listen": "127.0.0.1"/"listen": "0.0.0.0"/' /house/home.json
}
case ${1:-serve} in
new) shift; new "$@";;
user) shift; [ -e /house/home.json ] || new; exec $L/lava user /house "$@";;
module) shift; exec $L/lava module /house "$@";;
serve) [ -e /house/home.json ] || new; exec $L/lava serve /house $L/web $L/release 8123;;
*) exec $L/lava "$@";;
esac
