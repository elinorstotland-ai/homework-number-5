-- Dedicated, non-API schema for the separate Curious Minds chatbot.
-- PostgresSaver.setup() creates its pinned checkpoint tables in this schema.
CREATE SCHEMA topic_chatbot_checkpoints;
COMMENT ON SCHEMA topic_chatbot_checkpoints IS
  'Private LangGraph checkpoints for the Curious Minds topic-chatbot exercise.';
REVOKE ALL ON SCHEMA topic_chatbot_checkpoints FROM PUBLIC, anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA topic_chatbot_checkpoints
  REVOKE ALL ON TABLES FROM PUBLIC;
