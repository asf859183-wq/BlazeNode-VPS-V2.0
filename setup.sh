#!/usr/bin/env bash
# BlazeNodes LXC node setup (Debian/Ubuntu). Works on hosts WITHOUT KVM/nested virtualisation.
cd "$(dirname "$(readlink -f "$0")")"
SUDO=""; [ "$(id -u)" != 0 ] && SUDO="sudo"
$SUDO apt-get update -y
$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y python3 curl ca-certificates snapd
if ! command -v incus >/dev/null && ! command -v lxc >/dev/null; then
  if apt-cache show incus >/dev/null 2>&1; then $SUDO apt-get install -y incus; else $SUDO snap install lxd; export PATH="$PATH:/snap/bin"; fi
fi
if command -v incus >/dev/null; then $SUDO incus admin init --auto || true; $SUDO usermod -aG incus-admin "$USER" 2>/dev/null || true
else $SUDO lxd init --auto || true; $SUDO usermod -aG lxd "$USER" 2>/dev/null || true; fi
ARCH=$(uname -m); case "$ARCH" in aarch64|arm64) A=arm64;; *) A=amd64;; esac
[ -x ./cloudflared ] || command -v cloudflared >/dev/null || { curl -fL "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$A" -o cloudflared && chmod +x cloudflared; }
echo "Setup done. Log out/in (or run: newgrp lxd) so group changes apply, then: ./start.sh"
