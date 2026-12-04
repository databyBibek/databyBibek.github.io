# Durable offline scheduler

`OfflineScheduler` stores one task per synthetic source revision in the existing private SQLite registry. The task ID is stable on resubmission, and due times, attempts, leases and outcomes survive reopening. The source ID and revision are private. The read-only Studio view exposes bounded rows of status, times, attempts and fixed audit event codes to the authenticated owner.

Claims serialize under SQLite write transactions. The registry checks the exact revision and authorization when claiming extraction, sets the extraction deadline no later than the scheduler deadline, and rechecks its lease before reading and committing. Expired tasks become eligible again. A committed extraction is recognized on restart even if the process died before acknowledging the queue task. An interrupted, uncommitted extraction may be invoked again, so callbacks must have no external side effects. This is a local single-database design for multiple bounded workers sharing a filesystem with reliable SQLite locking. It is not a distributed scheduler.

Temporary read failures back off through the existing policy. Invalid content, missing rights, a changed revision, and an exhausted retry budget produce terminal outcomes. The default capacity is 1,000 retained tasks, including completed tasks, and the cap does not evict audit data. Queue retention management is a future task. The runner processes one invocation at a time and installs no services, timers, or schedules.

## Reproduce locally

From the repository root, with the pinned Python dependencies installed:

```sh
queue_dir="$(mktemp -d)"
PYTHONPATH=scripts python -m private_pilot.offline_queue "$queue_dir/queue.sqlite3" --initialize
PYTHONPATH=scripts python -m private_pilot.offline_queue "$queue_dir/queue.sqlite3"
PYTHONPATH=scripts python -m private_pilot.offline_queue "$queue_dir/queue.sqlite3"
```

The first run seeds only built-in fixtures. The second completes one task, holds one and leaves another queued for a future due time. The third reopens the same queue without repeating completed work. Run the existing [visual demo](LOCAL_VISUAL_REVIEW.md) and sign in to view **Offline Queue** in an isolated workspace.

Tests cover a real process exit, expiry and restart, loss of acknowledgement after commitment, stale finalizers, concurrent claims, retry backoff, idempotent enqueue, capacity, changed revisions, revoked rights, and SQLite integrity and foreign keys. The read-only HTTP summary requires an authenticated session and contains no source content, source identifiers, or lease credentials.

## Audit and preview recovery follow-up

The existing Activity Logs view includes append-only submit, approve and return events for each exact draft revision. Event writes share the review transaction, so rejected or stale actions cannot add an audit record. Older database rows still appear as legacy snapshots. No previous event history is inferred or backdated.

A synchronization journal records the exact owner-authorized revisions applied to the private preview destination. Recovery can rebuild a missing pointer from the latest journal entry only after authorization, revision matching, and package integrity checks. Replaying the repair is idempotent. Recovery refuses tampered packages, a mismatched current pointer, or a revoked owner session. The private preview index checks its destination pointers against the original release and package. The Studio marks staged entries that match that synchronized index. No public destination or unattended publisher is enabled.
