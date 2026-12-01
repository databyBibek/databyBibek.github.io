"""Explicitly initialize or advance a local offline synthetic queue."""

import argparse
import json
from pathlib import Path
import sqlite3
from time import time

from private_library.contracts import DiscoverySnapshot, Extraction, KnowledgeUnit, Observation, Page, Rights, SourceIdentity
from private_operations.intake import PROVIDER, SCOPE
from private_operations.scheduler import OfflineScheduler


MIME = {"text/plain"}


def initialize(queue):
    now = int(queue.clock())
    identifiers = ("fixture-ready", "fixture-held", "fixture-future")
    sources = tuple(Observation(SourceIdentity(PROVIDER, identifier), "1", "text/plain") for identifier in identifiers)
    results = queue.reconcile(DiscoverySnapshot(SCOPE, now, False, sources))
    for item, source in zip(results, sources, strict=True):
        if source.identity.file_id != "fixture-held":
            queue.set_rights(item.source_id, item.revision, Rights("owned", "internal", True, "denied"))
        due_at = now + 3600 if source.identity.file_id == "fixture-future" else now
        queue.enqueue(item.source_id, item.revision, due_at=due_at)


def extract(lease):
    if lease.identity.file_id not in {"fixture-ready", "fixture-future"} or lease.revision != "1":
        raise ValueError("unsupported_fixture")
    return Extraction(lease.identity, lease.revision, "offline-fixture-v1",
                      (KnowledgeUnit("unit", "A lease reserves a unit of synthetic work.", Page(1)),))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="Path under an existing owner-only private directory")
    parser.add_argument("--initialize", action="store_true", help="Seed a fresh synthetic database")
    args = parser.parse_args()
    try:
        if args.initialize == args.database.exists():
            raise ValueError("initialization_boundary")
        with OfflineScheduler(args.database, supported_mime_types=MIME, clock=time) as queue:
            if args.initialize:
                initialize(queue)
                result = {"initialized": True}
            else:
                result = {"outcomes": queue.run_due(extract), "counts": queue.queue_snapshot()["counts"]}
    except KeyboardInterrupt:
        parser.exit(130, "offline_queue_interrupted\n")
    except (OSError, ValueError, sqlite3.Error):
        parser.exit(1, "offline_queue_unavailable\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
