#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mode=${1:?Usage: run_day.sh smoke|pilot|day [peak_tps=5] [seconds=20] [workload=mixed] [payload=standard]}
peak=${2:-5}
seconds=${3:-20}
workload=${4:-mixed}
payload=${5:-standard}
case "$payload" in
  standard) write_script=workloads/write.sql ;;
  heavy|heavy_snapshot) write_script=workloads/write_heavy.sql ;;
  *) exit 2 ;;
esac
[[ $peak =~ ^[1-9][0-9]*$ && $seconds =~ ^[1-9][0-9]*$ ]]
case "$mode" in
  smoke) hours=(0 11); seconds=5 ;;
  pilot) hours=(11) ;;
  day) hours=({0..23}) ;;
  *) exit 2 ;;
esac
case "$workload" in
  mixed) scripts=(-f workloads/read.sql@40 -f "$write_script@60") ;;
  read) scripts=(-f workloads/read.sql) ;;
  write) scripts=(-f "$write_script") ;;
  *) exit 2 ;;
esac
mkdir -p runs
exec 9>runs/.day.lock
flock -n 9
out="runs/$(TZ=Asia/Bangkok date +%Y%m%d_%H%M%S)_${mode}_${workload}"
if [[ $payload != standard ]]; then out+="_heavy"; fi
mkdir "$out"
printf '%s\n' "$out"
export PGHOST=192.168.123.10 PGPORT=5432 PGDATABASE=csdl_bench PGUSER=bench_admin
export PGPASSFILE="$PWD/../vm/.pgpass" LC_ALL=C
psql_cmd=(psql -X -w -v ON_ERROR_STOP=1)
vm=(ssh -o BatchMode=yes -i ../.state/id_ed25519 -o UserKnownHostsFile=../.state/known_hosts lab@192.168.123.10)
dump=backups/baseline_A.dump
if [[ $payload != heavy_snapshot ]]; then
  archive=$(mktemp)
  trap 'rm -f "$archive"' EXIT
  "${vm[@]}" 'sudo docker exec -i exam-csdl-db-postgres-1 pg_restore --exit-on-error --file=-' < "$dump" > "$archive"
  sha256sum "$dump" > "$out/baseline.sha256"
else
  printf '%s\n' heavy-baseline-a > "$out/source-snapshot.txt"
fi
weights=(1 1 1 1 1 2 3 4 5 5 6 10 10 6 4 4 4 5 5 10 10 10 4 2)
echo 'run_id,variant,hour,rate,clients,threads,seconds,workload,distribution,instance,payload' > "$out/manifest.csv"
for variant in A B; do
  for hour in "${hours[@]}"; do
    rate=$(awk -v n="$((peak * weights[hour]))" 'BEGIN {printf "%.1f",n/10}')
    printf '%s,%s,%02d,%s,2,1,%s,%s,uniform,exam-csdl-db,%s\n' "${out##*/}" "$variant" "$hour" "$rate" "$seconds" "$workload" "$payload" >> "$out/manifest.csv"
  done
done
bench=(pgbench -n -M prepared -c 2 -j 1 -L 2000 -D min_conversation=1 -D max_conversation=5000)
for variant in A B; do
  mkdir "$out/$variant"
  if [[ $payload == heavy_snapshot ]]; then
    bash start_snapshot_overlay.sh "${out##*/}_$variant.qcow2" > "$out/$variant/restore.log" 2>&1
    baseline=$("${psql_cmd[@]}" -Atc "SELECT count(*), max(message_id), min(message_id) FROM chatbench.messages")
    [[ $baseline == '1127054|1127354|1' ]]
    state=$("${psql_cmd[@]}" -Atc "SELECT last_value,is_called FROM chatbench.messages_message_id_seq; SELECT coalesce(to_regclass('chatbench.messages_history_idx')::text, 'absent'); SELECT octet_length(body) FROM chatbench.messages WHERE message_id=1")
    [[ $state == $'1127356|f\nabsent\n8192' ]]
    printf '%s\n%s\n' "$baseline" "$state" >> "$out/$variant/restore.log"
  else
    { printf 'DROP SCHEMA chatbench CASCADE;\n'; cat "$archive"; } |
      "${psql_cmd[@]}" --single-transaction -f - > "$out/$variant/restore.log" 2>&1
  fi
  if [[ $payload == heavy ]]; then
    "${psql_cmd[@]}" -f sql/heavy_payload.sql >> "$out/$variant/restore.log" 2>&1
    "${psql_cmd[@]}" -c "SELECT pg_size_pretty(pg_total_relation_size('chatbench.messages')) AS relation_size, octet_length(body) AS sample_body_bytes FROM chatbench.messages LIMIT 1" >> "$out/$variant/restore.log"
  fi
  if [[ $variant == B ]]; then "${psql_cmd[@]}" -f sql/index_b.sql >> "$out/$variant/restore.log" 2>&1; fi
  "${psql_cmd[@]}" -c 'ANALYZE chatbench.messages;' >> "$out/$variant/restore.log"
  "${psql_cmd[@]}" -c 'EXPLAIN (ANALYZE, BUFFERS) SELECT message_id, role, body, created_at FROM chatbench.messages WHERE conversation_id=1 ORDER BY created_at DESC,message_id DESC LIMIT 100' > "$out/$variant/plan.txt"
  "${bench[@]}" -R "$peak" -T 10 --random-seed=42 -f workloads/read.sql > "$out/$variant/warmup.log" 2>&1
  sleep 30
  for hour in "${hours[@]}"; do
    printf -v label '%02d' "$hour"
    dir="$out/$variant/$label"
    mkdir "$dir"
    rate=$(awk -v n="$((peak * weights[hour]))" 'BEGIN {printf "%.1f",n/10}')
    deadline=$(python3 -c 'import time,sys; print(time.monotonic()+int(sys.argv[1]))' "$seconds")
    date -u +%FT%T.%NZ > "$dir/start_utc"
    status=0
    "${bench[@]}" -T "$seconds" -R "$rate" --random-seed="$((20261208+hour))" --failures-detailed -l --log-prefix="$dir/transactions" "${scripts[@]}" > "$dir/summary.txt" 2>&1 || status=$?
    date -u +%FT%T.%NZ > "$dir/process_end_utc"
    if ((status == 0)); then
      python3 -c 'import time,sys; time.sleep(max(0,float(sys.argv[1])-time.monotonic()))' "$deadline"
    fi
    date -u +%FT%T.%NZ > "$dir/end_utc"
    printf '%s\n' "$status" > "$dir/exit_code"
    printf '%s %s exit=%s\n' "$variant" "$label" "$status"
    if ((status)); then break; fi
  done
done
