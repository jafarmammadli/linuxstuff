#!/bin/sh
# Start kaliControl, from this folder or from its installed copy.
cd "$(dirname "$(readlink -f "$0")")" && exec /usr/bin/python3 -m kalicontrol "$@"
