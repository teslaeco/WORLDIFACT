-- Original: teslaeco/Froge-MPC-2-test d3f61b842dcfeda2ed794210caafc391919a75be
-- oracle_connector/server.py initialize(), source blob ac0ef28c11385709269a79f88b0d43ef517a15e7
CREATE TABLE jobs (
    id TEXT PRIMARY KEY,
    prompt TEXT NOT NULL,
    state TEXT NOT NULL,
    detail TEXT NOT NULL,
    created REAL NOT NULL,
    updated REAL NOT NULL
);
