-- Original: teslaeco/WORLDIFACT 88cac55e296dc7517e84252fa66dba20ec15090d
-- tools/oracle_admission/durable_inbox.py Inbox.__init__()
CREATE TABLE admissions (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    payload BLOB NOT NULL,
    phase TEXT NOT NULL CHECK(phase IN ('staged','authorized','queued','uncertain','blocked')),
    preparations INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL,
    updated REAL NOT NULL
);
