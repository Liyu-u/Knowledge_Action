#!/bin/bash
set -eu
cd /opt/ka-app
export PYTHONPATH=/opt/vera-exhibit/web-env/lib/python3.12/site-packages
export HOME=/opt/ka-app/evidence
exec ./runtime/bin/python3 -u gateway.py
