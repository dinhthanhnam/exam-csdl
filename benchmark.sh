#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
export PGHOST=${PGHOST:-192.168.123.10} PGPORT=${PGPORT:-5432} PGUSER=bench_admin PGDATABASE=csdl_bench
export PGPASSFILE="$PWD/vm/.pgpass"
case ${1:-check} in
  check)
    pg_isready
    psql -X -v ON_ERROR_STOP=1 -c 'SELECT version(), inet_server_addr();'
    ;;
  init)
    # Run explicitly: reinitializes pgbench tables in the dedicated bench DB.
    pgbench -i -s "${2:-10}"
    ;;
  run)
    pgbench -c "${2:-4}" -j "${3:-2}" -T "${4:-30}" -P 5
    ;;
  *) echo 'Usage: benchmark.sh check | init [scale=10] | run [clients=4] [jobs=2] [seconds=30]' >&2; exit 2 ;;
esac
