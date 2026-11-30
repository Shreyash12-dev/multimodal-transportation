#!/usr/bin/env bash
# `nginx -t` on deploy/nginx with a throwaway self-signed certificate (CI job deploy-config).
set -euo pipefail
cd "$(dirname "$0")"

name="nginx-test-$$"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
# The certificate is made inside the container, so nothing is written to the checkout.
docker create --name "$name" -e DOMAIN=api.example.test -e NGINX_ENVSUBST_FILTER=DOMAIN nginx:1.27-alpine \
    sh -c 'sleep 120' >/dev/null
docker cp nginx/templates/. "$name:/etc/nginx/templates"
docker start "$name" >/dev/null
docker exec "$name" sh -ec '
    apk add --no-cache openssl >/dev/null
    dir=/etc/letsencrypt/live/api.example.test
    mkdir -p "$dir" /var/www/certbot
    openssl req -x509 -nodes -newkey rsa:2048 -days 1 -subj /CN=api.example.test \
        -keyout "$dir/privkey.pem" -out "$dir/fullchain.pem" 2>/dev/null
    /docker-entrypoint.d/20-envsubst-on-templates.sh
    nginx -t
'
