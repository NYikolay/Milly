FROM nginx:1.31.8-alpine
RUN apk add --no-cache gettext
COPY entrypoint.sh /usr/local/bin/nginx-entrypoint.sh
COPY templates /etc/nginx/templates
RUN chmod +x /usr/local/bin/nginx-entrypoint.sh
EXPOSE 80 443
ENTRYPOINT ["/usr/local/bin/nginx-entrypoint.sh"]
