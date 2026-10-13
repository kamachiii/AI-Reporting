-- Native Vanna transcripts and request state belong to an application chat
-- User and branch ownership is checked through conversations on every access
CREATE TABLE IF NOT EXISTS vanna_conversation_states (
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    stream_key TEXT NOT NULL,
    transcript JSONB,
    state JSONB NOT NULL DEFAULT '{}'::jsonb,
    revision BIGINT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (conversation_id, stream_key)
);
ALTER TABLE vanna_conversation_states ADD COLUMN IF NOT EXISTS processing_token TEXT;
ALTER TABLE vanna_conversation_states ADD COLUMN IF NOT EXISTS processing_until TIMESTAMPTZ;
