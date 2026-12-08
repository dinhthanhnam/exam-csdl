#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ $# != 9 ]]; then
  echo 'Usage: run.sh RUN_ID A|B read|write|mixed RATE CLIENTS SECONDS LATENCY_MS REPETITION uniform|hot' >&2
  exit 2
fi
run_id=$1 variant=$2 workload=$3 rate=$4 clients=$5 seconds=$6 latency=$7 repetition=$8 distribution=$9
if [[ $run_id == auto ]]; then run_id="$(TZ=Asia/Bangkok date +%Y%m%d_%H%M%S)_${variant}_${workload}"; fi
[[ $run_id =~ ^[a-zA-Z0-9_-]+$ && $variant =~ ^(A|B)$ && $workload =~ ^(read|write|mixed)$ && $distribution =~ ^(uniform|hot)$ ]] || exit 2
[[ $rate =~ ^[1-9][0-9]*$ && $clients =~ ^[1-9][0-9]*$ && $seconds =~ ^[1-9][0-9]*$ && $latency =~ ^[1-9][0-9]*$ && $repetition =~ ^[1-9][0-9]*$ ]] || exit 2
export PGHOST=192.168.123.10 PGPORT=5432 PGUSER=bench_admin PGDATABASE=csdl_bench
export PGPASSFILE="$PWD/../vm/.pgpass"
index_count=$(psql -X -At -v ON_ERROR_STOP=1 -c "SELECT count(*) FROM pg_indexes WHERE schemaname='chatbench' AND indexname='messages_history_idx'")
[[ ($variant == A && $index_count == 0) || ($variant == B && $index_count == 1) ]] || { echo 'Index does not match requested variant.' >&2; exit 1; }
min=1; max=5000
if [[ $distribution == hot ]]; then max=10; fi
scripts=()
case $workload in
  read) scripts=(-f workloads/read.sql); read_weight=100; write_weight=0 ;;
  write) scripts=(-f workloads/write.sql); read_weight=0; write_weight=100 ;;
  mixed) scripts=(-f workloads/read.sql@80 -f workloads/write.sql@20); read_weight=80; write_weight=20 ;;
esac
mkdir -p runs
mkdir "runs/$run_id"
dir="$PWD/runs/$run_id"
start=$(date -u +%Y-%m-%dT%H:%M:%SZ)
printf 'run_id=%s\nvariant=%s\nworkload=%s\nrate=%s\nclients=%s\nseconds=%s\nlatency_ms=%s\nrepetition=%s\ndistribution=%s\nread_weight=%s\nwrite_weight=%s\nstart_utc=%s\n' "$run_id" "$variant" "$workload" "$rate" "$clients" "$seconds" "$latency" "$repetition" "$distribution" "$read_weight" "$write_weight" "$start" > "$dir/metadata.txt"
set +e
pgbench -n -M prepared -c "$clients" -j 1 -T "$seconds" -R "$rate" -L "$latency" -P 5 --progress-timestamp --random-seed=20261208 --failures-detailed -l --log-prefix="$dir/transactions" -D min_conversation="$min" -D max_conversation="$max" "${scripts[@]}" > "$dir/summary.txt" 2>&1
status=$?
set -e
printf 'end_utc=%s\nexit_code=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$status" >> "$dir/metadata.txt"
python3 log_to_csv.py "$run_id"
cat "$dir/summary.txt"
exit "$status"
