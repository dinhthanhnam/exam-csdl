\set user_id random(1, 1000)
SELECT conversation_id, title, created_at
FROM chatbench.conversations
WHERE owner_user_id = :user_id
ORDER BY created_at DESC, conversation_id DESC
LIMIT 100;
