#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# Replaces only chatbench, including any extra indexes introduced after the dump.
# Run with all benchmark writers stopped.
ssh -i ../.state/id_ed25519 -o UserKnownHostsFile=../.state/known_hosts lab@192.168.123.10 \
 'sudo docker exec exam-csdl-db-postgres-1 psql -X -U bench_admin -d csdl_bench -v ON_ERROR_STOP=1 -c "DROP SCHEMA chatbench CASCADE"'
ssh -i ../.state/id_ed25519 -o UserKnownHostsFile=../.state/known_hosts lab@192.168.123.10 \
 'sudo docker exec -i exam-csdl-db-postgres-1 pg_restore -U bench_admin -d csdl_bench --single-transaction --exit-on-error' < backups/baseline_A.dump
ssh -i ../.state/id_ed25519 -o UserKnownHostsFile=../.state/known_hosts lab@192.168.123.10 \
 'sudo docker exec exam-csdl-db-postgres-1 psql -X -U bench_admin -d csdl_bench -v ON_ERROR_STOP=1 -c "ANALYZE chatbench.users; ANALYZE chatbench.conversations; ANALYZE chatbench.messages;"'
