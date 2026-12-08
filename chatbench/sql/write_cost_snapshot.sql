SELECT clock_timestamp() AS captured_at,
       pg_postmaster_start_time() AS server_start,
       s.dbid, s.userid, s.queryid, s.query, s.stats_since,
       s.calls, s.rows, s.wal_bytes, s.wal_records, s.wal_fpi,
       i.stats_reset, i.dealloc, c.num_timed, c.num_requested,
       c.stats_reset AS checkpoint_stats_reset
FROM chatbench.pg_stat_statements s
CROSS JOIN chatbench.pg_stat_statements_info i
CROSS JOIN pg_stat_checkpointer c
WHERE s.dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
  AND s.userid = (SELECT oid FROM pg_roles WHERE rolname = current_user)
  AND s.toplevel
  AND s.query ~* '^INSERT INTO chatbench[.]messages [(]conversation_id, role, body[)]\s+VALUES\s*[(]'
  AND s.query ~* 'repeat[(]md5[(]';
