CREATE TABLE registry (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    scope TEXT NOT NULL,
    observed_at INTEGER NOT NULL
);

CREATE TABLE sources (
    id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    file_id TEXT NOT NULL,
    availability TEXT NOT NULL CHECK (availability IN ('available', 'missing', 'deleted', 'inaccessible')),
    current_revision TEXT NOT NULL,
    UNIQUE (provider, file_id),
    FOREIGN KEY (id, current_revision) REFERENCES revisions (source_id, revision)
        DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE revisions (
    id INTEGER PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES sources (id),
    revision TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    created_at TEXT,
    modified_at TEXT,
    exact_sha256 TEXT,
    status TEXT NOT NULL CHECK (status IN ('held', 'unsupported', 'pending', 'processing', 'failed', 'completed', 'duplicate')),
    ownership TEXT NOT NULL DEFAULT 'unknown' CHECK (ownership IN ('unknown', 'owned', 'licensed', 'authorized')),
    sensitivity TEXT NOT NULL DEFAULT 'unknown' CHECK (sensitivity IN ('unknown', 'public', 'internal', 'restricted')),
    processing_right INTEGER NOT NULL DEFAULT 0 CHECK (processing_right IN (0, 1)),
    publication_right TEXT NOT NULL DEFAULT 'unknown' CHECK (publication_right IN ('unknown', 'denied', 'authorized')),
    duplicate_of INTEGER REFERENCES revisions (id),
    extractor_version TEXT,
    lease_token TEXT,
    lease_until INTEGER,
    UNIQUE (source_id, revision),
    CHECK ((status = 'processing') = (lease_token IS NOT NULL AND lease_until IS NOT NULL)),
    CHECK ((status = 'duplicate') = (duplicate_of IS NOT NULL))
);

CREATE INDEX revisions_fingerprint ON revisions (exact_sha256, mime_type) WHERE exact_sha256 IS NOT NULL;

CREATE TABLE events (
    id INTEGER PRIMARY KEY,
    revision_id INTEGER NOT NULL REFERENCES revisions (id),
    happened_at INTEGER NOT NULL,
    event TEXT NOT NULL
);

CREATE INDEX events_by_revision ON events (revision_id, id);

CREATE TABLE units (
    revision_id INTEGER NOT NULL REFERENCES revisions (id),
    unit_key TEXT NOT NULL,
    content TEXT NOT NULL,
    location_kind TEXT NOT NULL,
    location_json TEXT NOT NULL,
    quality TEXT NOT NULL CHECK (quality IN ('usable', 'uncertain')),
    classification_status TEXT NOT NULL DEFAULT 'unclassified'
        CHECK (classification_status IN ('unclassified', 'ambiguous', 'classified')),
    taxonomy_version INTEGER CHECK (taxonomy_version >= 1),
    PRIMARY KEY (revision_id, unit_key)
);

PRAGMA user_version = 1;
