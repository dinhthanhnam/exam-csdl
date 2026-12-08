"""Aggregate a day manifest, pgbench logs and raw Prometheus samples."""
import csv
import datetime as dt
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(sys.argv[1])
manifest = list(csv.DictReader((ROOT / 'manifest.csv').open()))
raw = {}
rows = []
daily = {}
weights = {'mixed': ('read', 'write'), 'read': ('read',), 'write': ('write',)}


def p95(samples):
    return sorted(samples)[math.ceil(.95 * len(samples)) - 1] / 1000 if samples else None


def utc(path):
    return dt.datetime.fromisoformat(path.read_text().strip().replace('Z', '+00:00')).timestamp()


def prom(metric, instance, start, end, extra=''):
    query = f'{metric}{{job="exam-csdl-vm",instance="{instance}"{extra}}}[{math.ceil(end-start)+1}s]'
    params = urlencode({'query': query, 'time': end})
    with urlopen('http://127.0.0.1:9090/api/v1/query?' + params, timeout=10) as response:
        result = json.load(response)['data']['result']
    for series in result:
        series['values'] = [(ts, float(value)) for ts, value in series['values'] if start < ts <= end]
    return result


def metrics(row, start, end):
    names = ['up', 'node_cpu_seconds_total', 'node_memory_MemAvailable_bytes',
             'node_memory_MemTotal_bytes', 'node_disk_read_bytes_total', 'node_disk_written_bytes_total']
    series = {n: prom(n, row['instance'], start, end, ',device="vda"' if n.startswith('node_disk') else '') for n in names}
    raw[f"{row['variant']}/{row['hour']}"] = series
    health = series['up']
    if len(health) != 1 or any(v != 1 for _, v in health[0]['values']):
        return {'prom_status': 'target_gap'}
    values = [dict(s['values']) for n in names[1:] for s in series[n]]
    times = sorted(set.intersection(*(set(v) for v in values))) if values and all(series[n] for n in names[1:]) else []
    span = times[-1] - times[0] if times else 0
    result = {'prom_samples': len(times), 'prom_span_s': span}
    if len(times) < 3 or span < 9.75 or any(b-a > 7.5 for a,b in zip(times,times[1:])):
        return result | {'prom_status': 'insufficient_samples'}

    def delta(s):
        v = dict(s['values'])
        points = [v[t] for t in times]
        if any(b < a for a,b in zip(points,points[1:])):
            raise ValueError('counter_reset')
        return points[-1] - points[0]

    try:
        cpu = [(s['metric']['mode'], delta(s)) for s in series[names[1]] if s['metric']['mode'] not in ('guest','guest_nice')]
        total = sum(v for _,v in cpu)
        available, memory = [dict(series[n][0]['values']) for n in names[2:4]]
        return result | {
            'prom_status': 'ok',
            'cpu_pct': 100 * (1-sum(v for mode,v in cpu if mode == 'idle') / total),
            'ram_unavailable_pct': 100 * sum(1-available[t]/memory[t] for t in times)/len(times),
            'disk_read_kib_s': delta(series[names[4]][0])/span/1024,
            'disk_write_kib_s': delta(series[names[5]][0])/span/1024,
        }
    except (ValueError, ZeroDivisionError) as exc:
        return result | {'prom_status': str(exc)}


previous = {}
for row in manifest:
    variant, hour = row['variant'], row['hour']
    path = ROOT / variant / hour
    row['status'] = 'missing'
    row['scheduled_expected'] = float(row['rate']) * int(row['seconds'])
    if not (path / 'exit_code').exists():
        rows.append(row)
        continue
    start, end = utc(path / 'start_utc'), utc(path / 'end_utc')
    row.update(start_utc=(path/'start_utc').read_text().strip(), end_utc=(path/'end_utc').read_text().strip(),
               wall_s=end-start,
               process_end_utc=(path/'process_end_utc').read_text().strip() if (path/'process_end_utc').exists() else (path/'end_utc').read_text().strip(),
               transition_s=start-previous[variant] if variant in previous else None)
    previous[variant] = end
    status = int((path / 'exit_code').read_text())
    row['exit_code'] = status
    row['status'] = 'failed' if status else 'ok'
    samples = {'read': [], 'write': []}
    failed = skipped = late = 0
    logs = sorted(path.glob('transactions.*'))
    for file in logs:
        for line in file.read_text().splitlines():
            fields = line.split()
            latency = fields[2]
            if latency == 'skipped':
                skipped += 1
            elif not latency.isdecimal():
                failed += 1
            else:
                us = int(latency)
                samples[weights[row['workload']][int(fields[3])]].append(us)
                late += us > 2_000_000
    summary = (path / 'summary.txt').read_text()
    success = sum(map(len, samples.values()))
    count = re.search(r'^number of transactions actually processed: (\d+)', summary, re.M)
    match = re.search(r'^tps = ([\d.]+)', summary, re.M)
    reported = {}
    for key, title in [('failed', 'failed transactions'), ('skipped', 'transactions skipped'),
                       ('late', 'transactions above the 2000.0 ms latency limit')]:
        field = re.search(r'^number of ' + re.escape(title) + r': (\d+)', summary, re.M)
        reported[key] = int(field[1]) if field else None
    if not status and (not logs or not count or int(count[1]) != success or not match
                       or reported != dict(failed=failed, skipped=skipped, late=late)):
        row['status'] = 'incomplete_log'
    row.update(success=success, failed=failed, skipped=skipped, late=late)
    if row['status'] == 'ok':
        row['pgbench_tps'] = float(match[1])
        row['tps'] = success / (end - start)
        for kind, data in samples.items():
            row[f'{kind}_samples'] = len(data)
            row[f'{kind}_p95_ms'] = p95(data)
            daily.setdefault((variant,kind), []).extend(data)
    try:
        row.update(metrics(row,start,end))
    except (OSError, KeyError, ValueError) as exc:
        row['prom_status'] = str(exc)
    rows.append(row)


def write(name, data):
    with (ROOT / name).open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(dict.fromkeys(k for row in data for k in row)))
        writer.writeheader()
        writer.writerows(data)


write('day_intervals.csv', rows)
write('day_summary.csv', [
    dict(variant=v, workload=k, valid_intervals=sum(r['variant']==v and r['status']=='ok' for r in rows),
         expected_intervals=sum(r['variant']==v for r in rows), samples=len(data), p95_ms=p95(data))
    for (v,k),data in daily.items()
])
(ROOT/'prometheus_raw.json').write_text(json.dumps(raw))
print(f'{ROOT}: {len(rows)} intervals, {sum(r["status"]=="ok" for r in rows)} valid')
