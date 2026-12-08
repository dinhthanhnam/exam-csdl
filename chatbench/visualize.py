#!/usr/bin/env python3
"""Build exploratory A/B report from pgbench CSV and Prometheus range data."""
import argparse
import math
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent


def percentile(series):
    values = np.sort(series.dropna().to_numpy())
    return values[math.ceil(.95 * len(values)) - 1] if len(values) else np.nan


def load(run_id, window, minimum):
    folder = BASE / 'runs' / run_id
    meta = dict(line.split('=', 1) for line in (folder / 'metadata.txt').read_text().splitlines())
    tx = pd.read_csv(folder / 'transactions.csv')
    start = pd.to_datetime(meta['start_utc'], utc=True)
    tx['elapsed'] = (pd.to_datetime(tx['completed_at_utc'], utc=True) - start).dt.total_seconds()
    tx['bucket'] = np.floor(tx['elapsed'] / window).astype(int)
    prom = pd.read_csv(folder / 'prometheus.csv')
    prom['elapsed'] = (pd.to_datetime(prom['timestamp_utc'], utc=True) - start).dt.total_seconds()
    rows = []
    duration = (pd.to_datetime(meta['end_utc'], utc=True) - start).total_seconds()
    for bucket in range(math.ceil(duration / window)):
        left = bucket * window
        width = min(window, duration - left)
        part = tx[tx['bucket'] == bucket]
        good = part[part['status'] == 'success']
        row = {'run_id': run_id, 'window_start_s': left, 'window_end_s': left + width,
               'completed_per_s': len(good) / width,
               'skipped': (part['status'] == 'skipped').sum(),
               'failed': (~part['status'].isin(['success', 'skipped'])).sum(),
               'late': ((good['latency_ms'] > float(meta['latency_ms']))).sum()}
        for kind in ('read', 'write'):
            data = good.loc[good['workload'] == kind, 'latency_ms'].dropna()
            row[kind + '_samples'] = len(data)
            row[kind + '_p95_ms'] = percentile(data) if len(data) >= minimum else np.nan
        rows.append(row)
    windows = pd.DataFrame(rows)
    good = tx[tx['status'] == 'success']
    summary = {'run_id': run_id, 'variant': meta['variant'], 'workload': meta['workload'],
               'rate_target': int(meta['rate']), 'clients': int(meta['clients']),
               'duration_s': duration, 'distribution': meta['distribution'],
               'success': len(good), 'failed': (~tx['status'].isin(['success', 'skipped'])).sum(),
               'skipped': (tx['status'] == 'skipped').sum(),
               'late': (good['latency_ms'] > float(meta['latency_ms'])).sum(),
               'throughput_per_s': len(good) / duration,
               'failure_pct': 100 * (~tx['status'].isin(['success', 'skipped'])).sum() / len(tx) if len(tx) else np.nan,
               'skip_pct': 100 * (tx['status'] == 'skipped').sum() / len(tx) if len(tx) else np.nan,
               'wal_bytes_per_write': np.nan}
    for kind in ('read', 'write'):
        data = good.loc[good['workload'] == kind, 'latency_ms'].dropna()
        summary[kind + '_samples'] = len(data)
        summary[kind + '_p95_ms'] = percentile(data)
    return meta, windows, prom, summary


def timeline(run_id, windows, prom, output, window, minimum):
    fig, axes = plt.subplots(5, 1, figsize=(11, 14), sharex=True, constrained_layout=True)
    x = (windows.window_start_s + windows.window_end_s) / 2
    for kind in ('read', 'write'):
        axes[0].plot(x, windows[kind + '_p95_ms'], marker='o', label=kind)
    axes[0].set_ylabel('p95 (ms)'); axes[0].legend()
    axes[1].plot(x, windows.completed_per_s, marker='o', label='completed/s')
    for name in ('failed', 'late', 'skipped'):
        axes[1].plot(x, windows[name], marker='.', label=name + ' / window')
    axes[1].set_ylabel('TPS / count'); axes[1].legend(ncol=4)
    for metric, axis, label, scale in [('cpu_used_pct', 2, 'CPU (%)', 1),
        ('disk_read_bytes_per_second', 4, 'read', 1024),
        ('disk_write_bytes_per_second', 4, 'write', 1024)]:
        data = prom[prom.metric == metric]
        axes[axis].plot(data.elapsed, data.value / scale, marker='.', label=label)
    available = prom[prom.metric == 'memory_available_bytes'].set_index('elapsed')['value']
    total = prom[prom.metric == 'memory_total_bytes'].set_index('elapsed')['value']
    used = 100 * (1 - available / total)
    axes[3].plot(used.index, used.values, marker='.', color='tab:purple')
    axes[2].set_ylabel('CPU (%)'); axes[3].set_ylabel('RAM not available (%)')
    axes[4].set_ylabel('vda I/O (KiB/s)'); axes[4].legend(); axes[4].set_xlabel('Elapsed time (s)')
    for ax in axes: ax.grid(alpha=.25)
    fig.suptitle(f'{run_id} | window {window}s, p95 requires {minimum} samples')
    for ext in ('png', 'svg'): fig.savefig(output / f'{run_id}_timeline.{ext}', dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('run_ids', nargs='+')
    parser.add_argument('--window', type=int, default=10)
    parser.add_argument('--min-samples', type=int, default=20)
    parser.add_argument('--output', type=Path, default=BASE / 'reports' / 'read_pilot')
    args = parser.parse_args()
    if args.window <= 0 or args.min_samples <= 0: parser.error('window and min-samples must be positive')
    args.output.mkdir(parents=True, exist_ok=True)
    loaded = [load(r, args.window, args.min_samples) for r in args.run_ids]
    keys = ('workload', 'rate', 'clients', 'seconds', 'latency_ms', 'distribution', 'read_weight', 'write_weight')
    if len({tuple(item[0][k] for k in keys) for item in loaded}) != 1:
        raise SystemExit('Runs differ in workload, rate or other comparison parameters')
    summaries = pd.DataFrame([item[3] for item in loaded])
    summaries.to_csv(args.output / 'summary.csv', index=False)
    pd.concat([item[1] for item in loaded]).to_csv(args.output / 'windows.csv', index=False)
    for run_id, (_, windows, prom, _) in zip(args.run_ids, loaded):
        timeline(run_id, windows, prom, args.output, args.window, args.min_samples)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
    labels = summaries['variant'] + ' (' + summaries['run_id'] + ')'
    x = np.arange(len(labels)); width = .35
    for i, kind in enumerate(('read', 'write')):
        axes[0].bar(x + (i-.5)*width, summaries[kind+'_p95_ms'], width, label=kind)
    axes[0].set_ylabel('p95 successful transactions (ms, log scale)'); axes[0].set_yscale('log'); axes[0].legend()
    axes[1].bar(x, summaries['throughput_per_s']); axes[1].set_ylabel('Successful transactions/s')
    for ax in axes: ax.set_xticks(x, labels, rotation=12, ha='right'); ax.grid(axis='y', alpha=.25)
    fig.suptitle('Exploratory comparison at the same target rate')
    for ext in ('png', 'svg'): fig.savefig(args.output / f'comparison.{ext}', dpi=150)
    plt.close(fig)
    print(summaries.to_string(index=False))


if __name__ == '__main__': main()
