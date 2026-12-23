#!/bin/sh
# The official nginx entrypoint has rendered the isolated stack's template.
# OAuth callback URLs carry single-use codes. Keep other access logs intact.
set -eu
conf=/etc/nginx/conf.d/default.conf
sed -i 's|location /mcp/ {|location /mcp/ { access_log off;|' "$conf"
grep -qF 'location /mcp/ { access_log off;' "$conf"
