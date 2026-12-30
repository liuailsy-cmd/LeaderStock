-- Each file belongs to a single user. day is the actual Shanghai conversation date.
CREATE TABLE IF NOT EXISTS turns(
    id INTEGER PRIMARY KEY,
    day TEXT GENERATED ALWAYS AS (date(created,'unixepoch','+8 hours')) STORED,
    session TEXT NOT NULL,
    question TEXT GENERATED ALWAYS AS (json_extract(body,'$.question')) VIRTUAL,
    answer TEXT GENERATED ALWAYS AS (json_extract(body,'$.answer')) VIRTUAL,
    research_day TEXT GENERATED ALWAYS AS (json_extract(body,'$.day')) VIRTUAL,
    created INTEGER NOT NULL,
    body TEXT NOT NULL CHECK(json_valid(body)),
    summary TEXT
);
CREATE INDEX IF NOT EXISTS turns_by_day ON turns(day,id);
CREATE INDEX IF NOT EXISTS turns_by_session ON turns(session,id);

CREATE TABLE IF NOT EXISTS skills(
    name TEXT PRIMARY KEY,
    version INTEGER NOT NULL,
    body TEXT NOT NULL,
    enabled INTEGER NOT NULL,
    created INTEGER,
    source TEXT NOT NULL DEFAULT 'user'
);

CREATE TABLE IF NOT EXISTS research_workspaces(
    session TEXT PRIMARY KEY,
    turn_id INTEGER NOT NULL REFERENCES turns(id),
    goal TEXT NOT NULL,
    day TEXT,
    state TEXT NOT NULL,
    updated INTEGER NOT NULL,
    turns INTEGER NOT NULL DEFAULT 1,
    calls INTEGER NOT NULL DEFAULT 0,
    ok INTEGER NOT NULL DEFAULT 0,
    partial INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    evidence TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(evidence)),
    revision INTEGER,
    entries TEXT
);
