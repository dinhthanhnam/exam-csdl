"""Summarize write-only pgbench and statement-level WAL snapshots."""
import csv
import math
from pathlib import Path
import re
import sys

run = Path(sys.argv[1])


def read_row(path):
    with path.open() as file:
        rows = list(csv.DictReader(file))
    if len(rows) != 1:
        raise ValueError(f'{path} must contain exactly one matching row, found {len(rows)}')
    return rows[0]


def summarize(variant):
    directory = run / variant
    before = read_row(directory / 'wal_before.csv')
    after = read_row(directory / 'wal_after.csv')
    size = {key: int(value) for key, value in read_row(directory / 'size_before.csv').items()}
    events = [line.split() for path in directory.glob('transactions.*')
              for line in path.read_text().splitlines()]
    values = sorted(int(event[2]) for event in events if event[2].isdigit())
    skipped = sum(event[2] == 'skipped' for event in events)
    failed = len(events) - len(values) - skipped
    summary = (directory / 'summary.txt').read_text()

    def reported(pattern):
        return re.search(pattern, summary, re.M)[1]

    if (len(values), failed, skipped) != tuple(int(reported(pattern)) for pattern in (
            r'^number of transactions actually processed: (\d+)',
            r'^number of failed transactions: (\d+)', r'^number of transactions skipped: (\d+)')):
        raise ValueError('Raw log counts do not agree with pgbench summary')
    inserted = int((directory / 'rows_after.txt').read_text()) - int((directory / 'rows_before.txt').read_text())
    fields = ('calls', 'rows', 'wal_bytes', 'wal_records', 'wal_fpi')
    changes = {field: int(after[field]) - int(before[field]) for field in fields}
    comparable = all(before[key] == after[key] for key in (
        'server_start', 'stats_reset', 'dealloc', 'checkpoint_stats_reset',
        'num_timed', 'num_requested', 'dbid', 'userid', 'queryid', 'stats_since'))
    valid = (comparable and all(value >= 0 for value in changes.values())
             and changes['calls'] == changes['rows'] == inserted == len(values) > 0 and failed == 0)
    percentile = lambda q: values[math.ceil(q * len(values)) - 1] / 1000 if values else None
    return dict(variant=variant, insert_success=len(values), rows_added=inserted, failed=failed, skipped=skipped,
                tps=float(reported(r'^tps = ([\d.]+)')), p50_ms=percentile(.50), p95_ms=percentile(.95),
                wal_bytes_per_insert=changes['wal_bytes'] / changes['calls'] if valid else None,
                wal_source='WAL của câu INSERT (pg_stat_statements)',
                **{f'{field}_delta': value for field, value in changes.items()},
                wal_status='ok' if valid else 'checkpoint/reset/count mismatch or failure', **size)


a, b = (summarize(variant) for variant in 'AB')
if a['row_count'] != b['row_count']:
    raise ValueError('Index sizes were captured at different row counts')
delta = {key: b[key] - value for key, value in a.items()
         if isinstance(value, (int, float)) and isinstance(b[key], (int, float))}
with (run / 'write_cost.csv').open('w', newline='') as file:
    writer = csv.DictWriter(file, fieldnames=list(a))
    writer.writeheader()
    writer.writerows([a, b, dict(variant='B - A', **delta)])
