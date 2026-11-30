#!/usr/bin/env bash
# First certificate for the API's domain (Let's Encrypt). Run once, before the first `up`, with ports 80 free
# and the domain's DNS already pointing at this VM. Afterwards the certbot service renews it.
#
#   cd deploy && DRY_RUN=1 ./init-letsencrypt.sh    # try first: checks DNS and port 80, saves no certificate
#   cd deploy && ./init-letsencrypt.sh              # the real certificate (Let's Encrypt limits these)
set -euo pipefail
cd "$(dirname "$0")"

ENV_FILE="${ENV_FILE:-.env.prod}"
[ -f "$ENV_FILE" ] || { echo "missing deploy/$ENV_FILE (copy env.prod.example)" >&2; exit 1; }
value() { grep -E "^$1=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- | tr -d '\r'; }
DOMAIN="$(value DOMAIN)"
EMAIL="$(value LETSENCRYPT_EMAIL)"
[ -n "$DOMAIN" ] && [ -n "$EMAIL" ] || { echo "set DOMAIN and LETSENCRYPT_EMAIL in $ENV_FILE" >&2; exit 1; }

compose=(docker compose --env-file "$ENV_FILE" -f docker-compose.prod.yml)
"${compose[@]}" stop nginx >/dev/null 2>&1 || true

args=(certonly --standalone --non-interactive --agree-tos --email "$EMAIL" --domain "$DOMAIN" --keep-until-expiring)
if [ "${DRY_RUN:-0}" = "1" ]; then args+=(--dry-run); fi

"${compose[@]}" run --rm --no-deps --publish 80:80 --entrypoint certbot certbot "${args[@]}"
if [ "${DRY_RUN:-0}" = "1" ]; then
    echo "Dry run passed for $DOMAIN. Now run ./init-letsencrypt.sh without DRY_RUN."
else
    echo "Certificate for $DOMAIN is ready. Start the stack: ${compose[*]} up -d --build"
fi
