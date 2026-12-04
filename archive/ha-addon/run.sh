#!/usr/bin/with-contenv sh
export DATA_DIR=/data
export SHARE_DIR=/share/car-inventory
export STATIC_DIR=/
export PORT=8099
exec python3 /server.py
