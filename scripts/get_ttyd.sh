#!/usr/bin/env bash
# Downloads ttyd 1.7.7 into bin/ (git-ignored). No sudo. The checksum is fixed here on purpose.
# Do not use Ubuntu's apt version (1.6.3) with these labs: the options differ.
set -eo pipefail
cd "$(dirname "$0")/.."
case "$(uname -m)" in
  x86_64)  sum=8a217c968aba172e0dbf3f34447218dc015bc4d5e59bf51db2f2cd12b7be4f55 ;;
  aarch64) sum=b38acadd89d1d396a0f5649aa52c539edbad07f4bc7348b27b4f4b7219dd4165 ;;   # RK3588
  *) echo "No checksum here for $(uname -m)" >&2; exit 1 ;;
esac
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
curl -fsSL --retry 3 -o "$tmp" "https://github.com/tsl0922/ttyd/releases/download/1.7.7/ttyd.$(uname -m)"
echo "$sum  $tmp" | sha256sum --check --quiet
mkdir -p bin
install -m 0755 "$tmp" bin/ttyd
bin/ttyd --version
