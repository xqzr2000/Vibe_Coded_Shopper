#!/usr/bin/env bash
# Runs once when a Codespace is created: Python requirements, then Chromium for browsing.
set -euo pipefail

python -m pip install --upgrade pip
pip install -r requirements-dev.txt

# The base image ships a Yarn apt source whose signing key no longer verifies
# (NO_PUBKEY 62D54FD4003F6525), which makes `apt-get update` fail and stops
# Playwright's system-library install. Nothing here uses Yarn, so drop that
# source first.
sudo rm -f /etc/apt/sources.list.d/yarn.list /etc/apt/sources.list.d/yarn*.list

python -m playwright install --with-deps chromium
