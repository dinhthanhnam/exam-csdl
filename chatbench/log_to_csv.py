#!/usr/bin/env python3
"""Convert pgbench -l logs from run.sh to a readable CSV."""
import csv
from datetime import datetime, timezone
from pathlib import Path
import sys

run = Path(__file__).resolve().parent / 'runs' / sys.argv[1]
metadata = dict(line.split('=', 1) for line in (run / 'metadata.txt').read_text().splitlines())
files = sorted(run.glob('transactions.*'))
if not files:
    raise SystemExit('No transaction logs found')

with (run / 'transactions.csv').open('w', newline='') as output:
    writer = csv.writer(output)
    writer.writerow(['run_id', 'client_id', 'transaction_no', 'workload', 'status',
                     'latency_ms', 'schedule_lag_ms', 'completed_at_utc', 'source_file'])
    for file in files:
        for line in file.read_text().splitlines():
            client, number, latency, script, seconds, micros, lag = line.split()
            workload = ('read' if script == '0' else 'write') if metadata['workload'] == 'mixed' else metadata['workload']
            status = 'success' if latency.isdecimal() else latency
            timestamp = datetime.fromtimestamp(int(seconds), timezone.utc).replace(microsecond=int(micros)).isoformat()
            writer.writerow([metadata['run_id'], client, number, workload, status,
                             f'{int(latency)/1000:.3f}' if status == 'success' else '',
                             f'{int(lag)/1000:.3f}', timestamp, file.name])
print(run / 'transactions.csv')
