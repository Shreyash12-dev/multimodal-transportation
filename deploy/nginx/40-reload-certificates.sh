#!/bin/sh
# Run by the nginx image at start (/docker-entrypoint.d). Reload every 6 hours, so a certificate renewed by the
# certbot service is picked up without a restart.
(
    while :; do
        sleep 6h
        nginx -s reload
    done
) &
