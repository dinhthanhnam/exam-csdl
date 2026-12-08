\set conversation_id random(:min_conversation, :max_conversation)
SELECT message_id, role, body, created_at
FROM chatbench.messages
WHERE conversation_id = :conversation_id
ORDER BY created_at DESC, message_id DESC
LIMIT 100;
