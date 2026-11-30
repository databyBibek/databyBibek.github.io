CREATE TABLE relationships (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    left_ref TEXT NOT NULL,
    right_ref TEXT NOT NULL,
    algorithm_version TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    confidence REAL CHECK (confidence BETWEEN 0 AND 1),
    UNIQUE (kind, left_ref, right_ref, algorithm_version)
);
CREATE INDEX relationships_left ON relationships (left_ref);
CREATE INDEX relationships_right ON relationships (right_ref);

CREATE TABLE relationship_events (
    id INTEGER PRIMARY KEY,
    relationship_id TEXT NOT NULL REFERENCES relationships (id),
    status TEXT NOT NULL CHECK (status IN ('inferred', 'proposed', 'verified', 'rejected')),
    happened_at INTEGER NOT NULL,
    evidence TEXT NOT NULL
);
CREATE INDEX relationship_events_history ON relationship_events (relationship_id, id);

CREATE TABLE collections (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('project', 'subject')),
    created_at INTEGER NOT NULL
);

CREATE TABLE membership_events (
    id INTEGER PRIMARY KEY,
    collection_id TEXT NOT NULL REFERENCES collections (id),
    member_ref TEXT NOT NULL,
    active INTEGER NOT NULL CHECK (active IN (0, 1)),
    happened_at INTEGER NOT NULL,
    evidence TEXT NOT NULL
);
CREATE INDEX membership_history ON membership_events (collection_id, member_ref, id);

CREATE TABLE publications (
    id TEXT PRIMARY KEY,
    canonical_path TEXT NOT NULL UNIQUE
);

CREATE TABLE publication_revisions (
    publication_id TEXT NOT NULL REFERENCES publications (id),
    revision TEXT NOT NULL,
    recorded_at INTEGER NOT NULL,
    PRIMARY KEY (publication_id, revision)
);

CREATE TABLE article_proposals (
    id TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    origin_ref TEXT NOT NULL,
    target_ref TEXT NOT NULL,
    evidence TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    UNIQUE (action, origin_ref, target_ref, evidence)
);

CREATE TABLE classification_reviews (
    id INTEGER PRIMARY KEY,
    revision_id INTEGER NOT NULL,
    unit_key TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('unclassified', 'ambiguous', 'classified')),
    category_id TEXT NOT NULL,
    taxonomy_version INTEGER NOT NULL CHECK (taxonomy_version >= 1),
    classifier_version TEXT NOT NULL,
    evidence TEXT NOT NULL,
    happened_at INTEGER NOT NULL,
    CHECK ((status = 'classified') = (category_id != '')),
    FOREIGN KEY (revision_id, unit_key) REFERENCES units (revision_id, unit_key),
    UNIQUE (revision_id, unit_key, status, category_id, taxonomy_version, classifier_version, evidence)
);

PRAGMA user_version = 2;
