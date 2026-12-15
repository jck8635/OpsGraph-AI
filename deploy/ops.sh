#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

release=.env.release
config=.env.production
[[ -f $config ]] || { echo "Copy deploy/.env.example to deploy/$config first." >&2; exit 1; }
exec 9>.ops.lock
flock -n 9 || { echo 'Another deployment or backup is running.' >&2; exit 1; }
unset OPSGRAPH_DIGEST

compose() {
  local flags=(--env-file "$config")
  if [[ -f $release ]]; then flags+=(--env-file "$release"); fi
  docker compose "${flags[@]}" -f compose.yml "$@"
}

deploy_release() {
  local digest=${1:-}
  [[ $digest =~ ^sha256:[a-f0-9]{64}$ ]] || { echo 'Expected an immutable sha256 image digest.' >&2; return 2; }
  if (
    export OPSGRAPH_DIGEST="$digest"
    compose pull api &&
    compose up -d --wait --wait-timeout 180 neo4j &&
    compose run --rm --no-deps api python -m backend.knowledge &&
    compose up -d --wait --wait-timeout 180 --no-build
  ); then
    printf 'OPSGRAPH_DIGEST=%s\n' "$digest" > .env.release.next
    mv -f .env.release.next "$release"
  else
    if [[ -f $release ]]; then
      echo 'Deployment failed. Starting the previous image.' >&2
      compose up -d --wait --wait-timeout 180 --no-build || echo 'Rollback requires inspection.' >&2
    fi
    return 1
  fi
}

backup() (
  stamp=$(date -u +%Y%m%dT%H%M%SZ)
  mkdir -p ../backups
  dest=$(mktemp -d "../backups/${stamp}.XXXXXX")
  if [[ -n $(compose --profile bench ps --status running -q postgres) ]]; then
    compose --profile bench exec -T postgres pg_dump -U opsgraph -d opsgraph -Fc > "$dest/postgres.dump"
    compose --profile bench exec -T postgres pg_restore -l < "$dest/postgres.dump" > /dev/null
  fi
  compose exec -T api python -c '
import sqlite3, sys
from pathlib import Path
with sqlite3.connect("/state/incidents.sqlite") as source, sqlite3.connect("/tmp/opsgraph-backup.sqlite") as copy:
    source.backup(copy)
    assert copy.execute("PRAGMA integrity_check").fetchone() == ("ok",)
p = Path("/tmp/opsgraph-backup.sqlite")
sys.stdout.buffer.write(p.read_bytes())
p.unlink()
' > "$dest/reports.sqlite"
  restart_graph=0
  if [[ -n $(compose ps --status running -q neo4j) ]]; then restart_graph=1; fi
  restore_graph() {
    if (( restart_graph )); then compose up -d --wait --wait-timeout 180 neo4j; fi
  }
  trap restore_graph EXIT
  compose stop neo4j
  compose run -T --rm --no-deps --entrypoint tar neo4j -C /data -czf - . > "$dest/neo4j-data.tar.gz"
  tar -tzf "$dest/neo4j-data.tar.gz" > /dev/null
  restore_graph
  trap - EXIT
  touch "$dest/COMPLETE"
  printf 'Backup: %s\n' "$dest"
)

case ${1:-} in
  deploy) deploy_release "${2:-}" ;;
  start) [[ -f $release ]]; compose up -d --wait --wait-timeout 180 --no-build ;;
  stop) [[ -f $release ]]; compose --profile edge --profile bench stop ;;
  status) compose --profile edge --profile bench ps ;;
  backup) [[ -f $release ]]; backup ;;
  *) echo 'Usage: ops.sh deploy DIGEST | start | stop | status | backup' >&2; exit 2 ;;
esac
