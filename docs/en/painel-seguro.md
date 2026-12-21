← [README](../../README.en.md)

# Dashboard password and reverse proxies

By default the dashboard listens on `127.0.0.1` only (this computer).

## Exposing it
Use `--host 0.0.0.0` and set a **password** in Settings (required off localhost). Cross-origin POSTs are rejected (CSRF).

## Reverse proxy
Put Nginx/Caddy with HTTPS in front and forward to port 8787. Keep the password on.

## Docker
`docker-compose.yml` publishes on `127.0.0.1`. Change it only if you know why.
