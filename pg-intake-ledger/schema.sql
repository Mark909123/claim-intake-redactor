-- requests, review_queue, and audit_ledger

CREATE TABLE requests(
    request_id TEXT PRIMARY KEY,
    raw_text TEXT NOT NULL,
    redacted_text TEXT,
    category TEXT,
    confidence FLOAT CHECK (confidence >= 0 AND confidence <= 1),
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'PROCESSED', 'NEEDS_REVIEW')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE review_queue(
    id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- when confidence is below 80%
    reason TEXT NOT NULL,
    resolved BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- a claim cannot get duplicate review spots with 'UNIQUE' 
    request_id TEXT NOT NULL UNIQUE REFERENCES requests(request_id)
);

CREATE TABLE audit_ledger(
    id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES requests(request_id),
    from_status TEXT,
    to_status TEXT NOT NULL,
    actor TEXT NOT NULL, --CHECK(actor IN ('system', ))
    details TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

