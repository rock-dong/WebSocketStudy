#!/usr/bin/env bash
# Self-signed certificate for localhost, for the wss exercise in Lab 08. certs/ is git-ignored.
set -eo pipefail
cd "$(dirname "$0")/.."
mkdir -p certs
openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
  -keyout certs/key.pem -out certs/cert.pem 2>/dev/null
chmod 600 certs/key.pem
echo "Created certs/cert.pem and certs/key.pem"
