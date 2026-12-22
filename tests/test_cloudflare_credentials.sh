#!/usr/bin/env bash
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL="$ROOT/install.sh"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
ACME_DIR="$tmp/acme"
mkdir -p "$ACME_DIR"
chmod 700 "$ACME_DIR"
file_uid() { stat -c '%u' "$1"; }
file_mode() { stat -c '%a' "$1"; }
acme_dir_safe() { [[ -d "$ACME_DIR" && ! -L "$ACME_DIR" && "$(file_uid "$ACME_DIR")" == 0 && "$(file_mode "$ACME_DIR")" == 700 ]]; }
cf_credential_file_safe() { local f="$ACME_DIR/cloudflare.ini"; [[ -f "$f" && ! -L "$f" && "$(file_uid "$f")" == 0 && "$(file_mode "$f")" == 600 ]]; }
# Extract the production helpers without executing the installer.
eval "$(sed -n '/^has_valid_cf_credential()/,/^}/p; /^write_cf_credential()/,/^}/p' "$INSTALL")"
cat > "$ACME_DIR/cloudflare.ini" <<'CRED'
dns_cloudflare_email = account@example.com
dns_cloudflare_api_key = global-key-placeholder
CRED
chmod 600 "$ACME_DIR/cloudflare.ini"
has_valid_cf_credential || { echo 'FAIL: Global API Key pair not accepted' >&2; exit 1; }
printf '%s\n' 'dns_cloudflare_api_token = token-placeholder' > "$ACME_DIR/cloudflare.ini"
chmod 600 "$ACME_DIR/cloudflare.ini"
has_valid_cf_credential || { echo 'FAIL: API token not accepted' >&2; exit 1; }
printf '%s\n' 'dns_cloudflare_email = account@example.com' > "$ACME_DIR/cloudflare.ini"
chmod 600 "$ACME_DIR/cloudflare.ini"
if has_valid_cf_credential; then echo 'FAIL: incomplete Global API Key pair accepted' >&2; exit 1; fi
printf 'PASS: Cloudflare API Token and Global API Key formats\n'
