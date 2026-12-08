CREATE INDEX messages_history_idx ON chatbench.messages (conversation_id, created_at DESC, message_id DESC);
ANALYZE chatbench.messages;
