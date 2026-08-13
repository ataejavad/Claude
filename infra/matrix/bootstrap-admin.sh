#!/usr/bin/env bash
# One-time bootstrap: create the Synapse server-admin account the backend's
# HttpxMatrixAdminClient needs to mint per-user access tokens via Synapse's
# "login as user" admin API (POST /_synapse/admin/v1/users/<id>/login).
#
# This is a genuine chicken-and-egg problem: minting a token for someone
# else requires already being a server admin, so the very first admin
# account cannot be created through that same mechanism. Shared-secret
# registration (the same API GOS uses for ordinary shadow accounts) is used
# here once, with admin: true, to solve it — see ADR-0009 "Identity
# bridging."
#
# Run once per environment, after matrix-synapse is up and healthy:
#   ./infra/matrix/bootstrap-admin.sh
# Paste the printed access_token into .env as GOS_MATRIX__ADMIN_ACCESS_TOKEN.
#
# Re-running is safe: Synapse rejects a duplicate username (M_USER_IN_USE)
# rather than creating a second admin, but a second run will NOT print a
# fresh token for the existing account — if the token is lost, use Synapse's
# own admin tooling (or re-register under a new username) to mint another.

set -euo pipefail

HOMESERVER_URL="${GOS_MATRIX_ADMIN_BASE_URL:-http://localhost:8008}"
ADMIN_USERNAME="${GOS_MATRIX_BOOTSTRAP_ADMIN_USERNAME:-gos-service-admin}"
SECRETS_FILE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/secrets.yaml"

if [[ ! -f "$SECRETS_FILE" ]]; then
  echo "error: $SECRETS_FILE not found — copy secrets.yaml.example to secrets.yaml and fill in registration_shared_secret first." >&2
  exit 1
fi

SHARED_SECRET="$(python3 -c "
import sys, yaml
with open(sys.argv[1]) as f:
    print(yaml.safe_load(f)['registration_shared_secret'])
" "$SECRETS_FILE")"

if [[ -z "$SHARED_SECRET" || "$SHARED_SECRET" == "REPLACE_ME" ]]; then
  echo "error: registration_shared_secret in $SECRETS_FILE is still a placeholder." >&2
  exit 1
fi

ADMIN_PASSWORD="$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")"

NONCE="$(curl -sf "${HOMESERVER_URL}/_synapse/admin/v1/register" | python3 -c "import sys, json; print(json.load(sys.stdin)['nonce'])")"

MAC="$(python3 -c "
import hashlib, hmac, sys
nonce, username, password, secret = sys.argv[1:5]
payload = '\x00'.join((nonce, username, password, 'admin'))
print(hmac.new(secret.encode(), payload.encode(), hashlib.sha1).hexdigest())
" "$NONCE" "$ADMIN_USERNAME" "$ADMIN_PASSWORD" "$SHARED_SECRET")"

RESPONSE="$(curl -sf -X POST "${HOMESERVER_URL}/_synapse/admin/v1/register" \
  -H "Content-Type: application/json" \
  -d "$(python3 -c "
import json, sys
nonce, username, password, mac = sys.argv[1:5]
print(json.dumps({'nonce': nonce, 'username': username, 'password': password, 'admin': True, 'mac': mac}))
" "$NONCE" "$ADMIN_USERNAME" "$ADMIN_PASSWORD" "$MAC")")"

ACCESS_TOKEN="$(echo "$RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['access_token'])")"

echo "Server-admin account '${ADMIN_USERNAME}' ready."
echo "Set this in .env:"
echo "GOS_MATRIX__ADMIN_ACCESS_TOKEN=${ACCESS_TOKEN}"
