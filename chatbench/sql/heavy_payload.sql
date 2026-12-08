-- Each body is exactly 8 KiB. EXTERNAL disables TOAST compression so the
-- repeated synthetic text still occupies the intended storage footprint.
ALTER TABLE chatbench.messages ALTER COLUMN body SET STORAGE EXTERNAL;
UPDATE chatbench.messages
SET body = repeat(md5(message_id::text), 256);
VACUUM (ANALYZE) chatbench.messages;
