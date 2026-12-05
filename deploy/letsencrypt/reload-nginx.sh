#!/bin/sh
# Certbot deploy hook: load a renewed certificate.
# Installed in /etc/letsencrypt/renewal-hooks/deploy/.
set -e
systemctl reload nginx
