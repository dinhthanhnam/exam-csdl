#!/usr/bin/env python3
"""Seed the empty ChatBench schema using psql COPY and reproducible random data."""
import datetime as dt
import os
from pathlib import Path
import random
import subprocess

ROOT = Path(__file__).resolve().parent.parent
SEED = 20261208
USERS = 1000
CONVERSATIONS = 5000
randomizer = random.Random(SEED)
base = dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc)
words = ('hello database query message index benchmark conversation transaction '
         'history performance example system response request').split()

env = os.environ.copy()
env.update(PGHOST='192.168.123.10', PGPORT='5432', PGUSER='bench_admin',
           PGDATABASE='csdl_bench', PGPASSFILE=str(ROOT / 'vm/.pgpass'))

with subprocess.Popen(['psql', '-X', '-v', 'ON_ERROR_STOP=1', '-q'],
                      stdin=subprocess.PIPE, text=True, env=env) as process:
    out = process.stdin
    out.write('BEGIN;\nLOCK TABLE chatbench.users, chatbench.conversations, chatbench.messages IN ACCESS EXCLUSIVE MODE;\n')
    out.write("DO $$ BEGIN IF EXISTS (SELECT 1 FROM chatbench.users) OR EXISTS (SELECT 1 FROM chatbench.conversations) OR EXISTS (SELECT 1 FROM chatbench.messages) THEN RAISE EXCEPTION 'ChatBench tables must be empty'; END IF; END $$;\n")
    out.write('COPY chatbench.users (user_id, created_at) FROM STDIN;\n')
    for user_id in range(1, USERS + 1):
        created = base + dt.timedelta(days=randomizer.randrange(365))
        out.write(f'{user_id}\t{created.isoformat()}\n')
    out.write('\\.\nCOPY chatbench.conversations (conversation_id, owner_user_id, title, created_at) FROM STDIN;\n')
    created_times = []
    for conversation_id in range(1, CONVERSATIONS + 1):
        created = base + dt.timedelta(days=365 + randomizer.randrange(365))
        created_times.append(created)
        out.write(f'{conversation_id}\t{randomizer.randint(1, USERS)}\tConversation {conversation_id}\t{created.isoformat()}\n')
    out.write('\\.\nCOPY chatbench.messages (message_id, conversation_id, role, body, created_at) FROM STDIN;\n')
    message_id = 0
    for conversation_id, created in enumerate(created_times, 1):
        # First ten conversations are the reproducible hot set for later workloads.
        count = randomizer.randint(500, 800) if conversation_id <= 10 else randomizer.randint(150, 300)
        for ordinal in range(count):
            message_id += 1
            role = 'user' if ordinal % 2 == 0 else 'assistant'
            length = randomizer.choices([5, 25, 100], weights=[50, 40, 10])[0]
            body = ' '.join(randomizer.choices(words, k=length))
            # Adjacent messages share timestamps, exercising the message_id tie breaker.
            timestamp = created + dt.timedelta(seconds=(ordinal // 2) * 30)
            out.write(f'{message_id}\t{conversation_id}\t{role}\t{body}\t{timestamp.isoformat()}\n')
    out.write('\\.\n')
    for table, column in [('users', 'user_id'), ('conversations', 'conversation_id'), ('messages', 'message_id')]:
        out.write(f"SELECT setval(pg_get_serial_sequence('chatbench.{table}', '{column}'), (SELECT max({column}) FROM chatbench.{table}));\n")
    out.write('ANALYZE chatbench.users; ANALYZE chatbench.conversations; ANALYZE chatbench.messages;\nCOMMIT;\n')
    out.close()
    if process.wait() != 0:
        raise SystemExit('Seed failed; transaction rolled back.')

print(f'seed={SEED} users={USERS} conversations={CONVERSATIONS} messages={message_id} hot_conversations=1-10')
