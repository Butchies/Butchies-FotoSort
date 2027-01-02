#!/bin/sh
. "${1:?}/env.sh"
if docker inspect "$NAME" >/dev/null 2>&1;then docker stop "$NAME" || exit 1;fi
