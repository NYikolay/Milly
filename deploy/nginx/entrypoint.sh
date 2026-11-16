#!/bin/sh
set -eu

: "${DOMAIN:?DOMAIN is required}"

template_dir=/etc/nginx/templates
conf_file=/etc/nginx/conf.d/default.conf
cert_dir="/etc/letsencrypt/live/$DOMAIN"

if [ -s "$cert_dir/fullchain.pem" ] && [ -s "$cert_dir/privkey.pem" ]; then
    echo "nginx: certificate found for $DOMAIN; using TLS config"
    envsubst '${DOMAIN}' < "$template_dir/default.conf.template" > "$conf_file"
else
    echo "nginx: certificate missing for $DOMAIN; using bootstrap config"
    envsubst '${DOMAIN}' < "$template_dir/bootstrap.conf.template" > "$conf_file"
fi

nginx -t

(
    while :; do
        sleep 21600
        if ! nginx -s reload; then
            echo "nginx: reload failed" >&2
        fi
    done
) &

exec nginx -g 'daemon off;'
