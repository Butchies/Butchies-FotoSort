#!/bin/sh
. "${1:?}/env.sh"
if docker inspect "$NAME" >/dev/null 2>&1;then docker stop "$NAME" || exit 1;fi
docker rm "$NAME" 2>/dev/null || :
sh "$1/disable-remote.sh" || :
case "$1" in */Nas_Prog/FotoSort) rm -rf "$1";; *) exit 1;; esac
