#!/usr/bin/env bash
# Local dev in one command: Postgres in Docker, the API and the screens natively
# with reload. Open http://localhost:3000.
#
# With a .env (copied from .env.example), secrets come from wherever its
# SECRETS_PROVIDER switch points: the file itself, or 1Password. Without a .env,
# the app starts in demo mode: fictional data (Sane's demo seed), one-click demo
# sign-in, no secrets needed. With a .env but no RESEND_API_KEY, emailed sign-in
# links are printed to the API's log.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
db_port="${BUGOUT_DEV_DB_PORT:-5432}"

docker compose -f "$root/deploy/compose.dev.yml" up -d --wait

export DATABASE_URL="postgresql://bugout:bugout@localhost:${db_port}/bugout"
export API_INTERNAL_URL="http://localhost:8000"

run=()
demo=0
if [ -f "$root/.env" ]; then
  run=("$root/scripts/with-secrets.sh")
else
  echo "dev.sh: no .env (copy .env.example), so starting in demo mode."
  export DEMO=1
  demo=1
  # sane-core's own keys: throwaway values, new each run (demo mode stores nothing
  # they'd need to read back).
  SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
  CONNECTIONS_MASTER_KEY="$(python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')"
  export SECRET_KEY CONNECTIONS_MASTER_KEY
fi

trap 'kill 0' EXIT

cd "$root/backend"
uv sync
"${run[@]}" uv run python -m app.cli db upgrade   # Sane's tables, then Bugout's
if [ "$demo" = 1 ]; then
  # Sane's demo seed; does nothing when the data is there. Sane's job worker
  # resets it on a schedule on the demo site; here, reset it by hand with
  # `uv run python -m app.cli demo reset` (or run `... jobs worker`).
  uv run python -m app.cli demo seed
fi
"${run[@]}" uv run uvicorn app.main:create_app --factory --reload --port 8000 &

cd "$root/frontend"
corepack enable >/dev/null 2>&1 || true
pnpm install
pnpm dev
