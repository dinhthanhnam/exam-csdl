#!/usr/bin/env python3
"""Save Prometheus range queries for a completed pgbench run."""
import csv
import datetime as dt
import json
from pathlib import Path
import sys
import urllib.parse
import urllib.request

run = Path(__file__).resolve().parent / 'runs' / sys.argv[1]
metadata = dict(line.split('=', 1) for line in (run / 'metadata.txt').read_text().splitlines())
start, end = metadata['start_utc'], metadata['end_utc']
selector = 'job="exam-csdl-vm",instance="exam-csdl-db"'
queries = {
    'up': f'up{{{selector}}}',
    'cpu_used_pct': f'100 * (1 - avg(rate(node_cpu_seconds_total{{{selector},mode="idle"}}[30s])))',
    'memory_available_bytes': f'node_memory_MemAvailable_bytes{{{selector}}}',
    'memory_total_bytes': f'node_memory_MemTotal_bytes{{{selector}}}',
    'disk_read_bytes_per_second': f'sum(rate(node_disk_read_bytes_total{{{selector},device="vda"}}[30s]))',
    'disk_write_bytes_per_second': f'sum(rate(node_disk_written_bytes_total{{{selector},device="vda"}}[30s]))',
}
raw = {}
rows = []
for name, query in queries.items():
    params = urllib.parse.urlencode({'query': query, 'start': start, 'end': end, 'step': '5s'})
    with urllib.request.urlopen('http://127.0.0.1:9090/api/v1/query_range?' + params, timeout=15) as response:
        result = json.load(response)
    if result['status'] != 'success' or not result['data']['result']:
        raise RuntimeError(f'No Prometheus data for {name}: {result}')
    raw[name] = {'query': query, 'response': result}
    for series in result['data']['result']:
        for timestamp, value in series['values']:
            rows.append([metadata['run_id'], name, dt.datetime.fromtimestamp(timestamp, dt.timezone.utc).isoformat(), value])
(run / 'prometheus.json').write_text(json.dumps({'start_utc': start, 'end_utc': end, 'step': '5s', 'queries': raw}, indent=2) + '\n')
with (run / 'prometheus.csv').open('w', newline='') as file:
    writer = csv.writer(file)
    writer.writerow(['run_id', 'metric', 'timestamp_utc', 'value'])
    writer.writerows(rows)
print(f'Saved {len(rows)} samples in {run / "prometheus.csv"}')
