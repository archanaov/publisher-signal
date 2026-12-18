#!/bin/sh
set -eu
# Only a strong bcrypt hash is accepted; no default or plaintext credential.
if ! printf '%s' "${PUBLISHER_SIGNAL_PASSWORD_HASH:-}" | grep -qE '^\$2[aby]\$(12|13|14)\$[./a-zA-Z0-9]{53}$'; then
    echo "Set PUBLISHER_SIGNAL_PASSWORD_HASH to a bcrypt cost 12–14 hash." >&2
    exit 1
fi
python -m streamlit run app.py --server.address=127.0.0.1 --server.port=8501 --server.headless=true --browser.gatherUsageStats=false &
app_pid=$!
proxy_pid=
cleanup() {
    kill "$app_pid" 2>/dev/null || true
    if [ -n "$proxy_pid" ]; then kill "$proxy_pid" 2>/dev/null || true; fi
}
trap cleanup EXIT
trap 'exit 143' TERM INT
retries=30
until python -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8501/_stcore/health",timeout=1).close()' 2>/dev/null; do
    if [ "$retries" -eq 0 ]; then echo "Streamlit did not start." >&2; exit 1; fi
    retries=$((retries-1))
    sleep 1
done
caddy run --config Caddyfile --adapter caddyfile &
proxy_pid=$!
while kill -0 "$app_pid" 2>/dev/null && kill -0 "$proxy_pid" 2>/dev/null; do sleep 2; done
exit 1
