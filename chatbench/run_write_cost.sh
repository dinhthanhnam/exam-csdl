#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PGHOST=192.168.123.10 PGPORT=5432 PGDATABASE=csdl_bench PGUSER=bench_admin LC_ALL=C
export PGPASSFILE="$PWD/../vm/.pgpass"
sql=(psql -X -w -v ON_ERROR_STOP=1)
vm=(ssh -o BatchMode=yes -i ../.state/id_ed25519 -o UserKnownHostsFile=../.state/known_hosts lab@192.168.123.10)
mkdir -p runs
exec 9>runs/.day.lock
flock -n 9
run="runs/$(TZ=Asia/Bangkok date +%Y%m%d_%H%M%S)_write_cost"
mkdir "$run"
printf '%s\n' "$run"
check_idle() {
  [[ $("${sql[@]}" -Atc "SELECT count(*) FROM pg_stat_activity WHERE backend_type IN ('client backend','autovacuum worker') AND pid <> pg_backend_pid()") == 0 ]]
}
snapshot() {
  "${sql[@]}" --csv -f sql/write_cost_snapshot.sql > "$1"
}
bench=(pgbench -n -M prepared -c 2 -j 1 -R 10 -L 2000 -D min_conversation=1 -D max_conversation=5000 -f workloads/write_heavy.sql)
check_idle
for variant in A B; do
  dir="$run/$variant"
  mkdir "$dir"
  bash start_snapshot_overlay.sh "${run##*/}_$variant.qcow2" > "$dir/restore.log" 2>&1
  state=$("${sql[@]}" -Atc "SELECT count(*), max(message_id) FROM chatbench.messages; SELECT last_value,is_called FROM chatbench.messages_message_id_seq; SELECT coalesce(to_regclass('chatbench.messages_history_idx')::text,'absent'); SELECT octet_length(body) FROM chatbench.messages WHERE message_id=1")
  [[ $state == $'1127054|1127354\n1127356|f\nabsent\n8192' ]]
  "${sql[@]}" -c "ALTER SYSTEM SET shared_preload_libraries = 'pg_stat_statements'" > "$dir/extension.log" 2>&1
  "${vm[@]}" 'sudo docker restart exam-csdl-db-postgres-1' >> "$dir/extension.log" 2>&1
  for ((i=0;i<60;i++)); do
    pg_isready -q -t 1 && break
    sleep 1
  done
  "${sql[@]}" -c 'CREATE EXTENSION IF NOT EXISTS pg_stat_statements WITH SCHEMA chatbench' -c 'SHOW shared_preload_libraries' >> "$dir/extension.log" 2>&1
  if [[ $variant == B ]]; then
    "${sql[@]}" -f sql/index_b.sql >> "$dir/restore.log" 2>&1
  fi
  "${sql[@]}" --csv -c "SELECT count(*) AS row_count, coalesce(pg_relation_size(to_regclass('chatbench.messages_history_idx')),0) AS history_index_bytes, pg_indexes_size('chatbench.messages'::regclass) AS all_index_bytes FROM chatbench.messages" > "$dir/size_before.csv"
  "${bench[@]}" -T 10 --random-seed=42 > "$dir/warmup.log" 2>&1
  "${sql[@]}" -Atc "SELECT count(*) FROM chatbench.messages" > "$dir/rows_before.txt"
  "${sql[@]}" -c CHECKPOINT > "$dir/checkpoint.log" 2>&1
  sleep 2
  check_idle
  snapshot "$dir/wal_before.csv"
  cmd=("${bench[@]}" -T 60 --random-seed=20261208 --failures-detailed -l --log-prefix="$dir/transactions")
  printf '%q ' "${cmd[@]}" > "$dir/command.txt"
  status=0
  "${cmd[@]}" > "$dir/summary.txt" 2>&1 || status=$?
  printf '%s\n' "$status" > "$dir/exit_code"
  sleep 2
  snapshot "$dir/wal_after.csv"
  check_idle
  "${sql[@]}" -Atc "SELECT count(*) FROM chatbench.messages" > "$dir/rows_after.txt"
  [[ $status == 0 ]]
done
python3 write_cost_report.py "$run"
