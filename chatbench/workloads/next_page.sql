-- Pass a valid cursor from a fixed baseline with -D conversation_id, cursor_id,
-- and cursor_epoch (whole UTC seconds); do not include cursor discovery in timing.
SELECT message_id, role, body, created_at
FROM chatbench.messages
WHERE conversation_id = :conversation_id
  AND (created_at, message_id) < (to_timestamp(:cursor_epoch), :cursor_id)
ORDER BY created_at DESC, message_id DESC
LIMIT 100;
