#!/usr/bin/env python3
"""So sánh trực quan hai lượt đọc tại cùng mức tải."""
from pathlib import Path
import math
import sys
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parent
run_ids = sys.argv[1:]
data = []
for run_id in run_ids:
    folder = root / 'runs' / run_id
    meta = dict(line.split('=', 1) for line in (folder / 'metadata.txt').read_text().splitlines())
    tx = pd.read_csv(folder / 'transactions.csv')
    vals = sorted(tx.loc[tx.status == 'success', 'latency_ms'])
    p95 = vals[math.ceil(len(vals) * .95) - 1]
    data.append((run_id, meta, tx, p95))
if len(data) != 2 or {d[1]['variant'] for d in data} != {'A', 'B'}:
    raise SystemExit('Cần một lượt A và một lượt B')
keys = ['workload', 'rate', 'clients', 'seconds', 'latency_ms', 'distribution']
if any(data[0][1][k] != data[1][1][k] for k in keys):
    raise SystemExit('Thông số A/B không khớp')
data.sort(key=lambda d: d[1]['variant'])
out = root / 'reports' / f'{data[0][0]}__{data[1][0]}'
out.mkdir(parents=True, exist_ok=True)
rows = []
for run_id, meta, tx, p95 in data:
    rows.append({'run_id': run_id, 'variant': meta['variant'], 'samples': (tx.status == 'success').sum(),
                 'p95_ms': p95, 'mean_ms': tx.loc[tx.status == 'success', 'latency_ms'].mean(),
                 'failed': (~tx.status.isin(['success', 'skipped'])).sum(), 'skipped': (tx.status == 'skipped').sum(),
                 'target_tps': meta['rate'], 'seconds': meta['seconds']})
pd.DataFrame(rows).to_csv(out / 'summary.csv', index=False)
fig, axes = plt.subplots(1, 2, figsize=(12, 5), constrained_layout=True)
colors = ['#c65038', '#167b75']
for ax, metric, label in [(axes[0], 'p95_ms', 'p95 latency (ms)'), (axes[1], 'mean_ms', 'Mean latency (ms)')]:
    for i, row in enumerate(rows):
        value = row[metric]
        ax.barh(i, value, color=colors[i], height=.55)
        ax.text(value, i, f'  {value:.2f} ms', va='center', fontsize=12, weight='bold')
    ax.set_yticks([0, 1], ['A: no history index', 'B: history index'])
    ax.invert_yaxis(); ax.set_xlabel(label); ax.set_xlim(0, max(r[metric] for r in rows)*1.3)
    ax.grid(axis='x', alpha=.2); ax.set_axisbelow(True)
fig.suptitle('Latest 100 messages | same input rate, same clients', fontsize=15, weight='bold')
fig.text(.5, -.02, 'One pilot pair; p95 includes schedule lag. Cache and background work may differ.', ha='center', fontsize=10)
for ext in ('png','svg'): fig.savefig(out / f'latency_comparison.{ext}', dpi=150, bbox_inches='tight')
plt.close(fig)
print(out)
