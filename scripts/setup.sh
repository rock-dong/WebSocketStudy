#!/usr/bin/env bash
# Creates .venv. Keeps access to the ROS Python packages installed by apt.
set -eo pipefail
cd "$(dirname "$0")/.."
/usr/bin/python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install --quiet -r requirements.txt
echo "OK. Now run: source scripts/env.sh"
