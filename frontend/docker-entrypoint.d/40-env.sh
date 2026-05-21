#!/bin/sh
set -eu

cat <<EOF >/usr/share/nginx/html/env.js
window.__APP_CONFIG__ = {
  VITE_API_BASE_URL: "${VITE_API_BASE_URL:-http://localhost:8000}"
};
EOF
