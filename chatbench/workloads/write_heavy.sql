\set conversation_id random(:min_conversation, :max_conversation)
\set body_id random(1, 1000000000)
INSERT INTO chatbench.messages (conversation_id, role, body)
VALUES (:conversation_id, 'user', repeat(md5(:body_id::text), 256));
