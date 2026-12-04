# Private synthetic pilot preparation

## What can run today

The local restore rehearsal creates two temporary databases using the current private registry and Editorial Studio schemas. It exercises only built-in synthetic data. It takes consistent SQLite snapshots after both writers close, packages them into one format-versioned recovery group with independent SHA-256 checks, encrypts the group with local GnuPG, and checks that an altered encrypted package is rejected. The successful restore checks SQLite integrity and foreign keys, read-only publication rights, unclassified evidence, a synthetic cross-store marker, the current editorial revision, prior review history and site settings. Temporary files and the GnuPG home are removed on normal exit. The command reports fixed counters only.

The GnuPG passphrase is a deliberately public test fixture. It provides **no confidentiality guarantee for real data**. The command takes no database paths, original material or credential inputs. Its private scratch directory contains plaintext working copies while the rehearsal runs. An abrupt machine or process loss can leave temporary files. Use an encrypted private scratch mount before any approved pilot and clean its residue during recovery. Do not use this fixture key, packaging mode, or command as a production backup policy.

Reproduce on a trusted local Linux host with CPython 3.12, local GnuPG and the pinned base dependencies.

```sh
python3 -m venv /tmp/dbb-pilot-venv
/tmp/dbb-pilot-venv/bin/python -m pip install --require-hashes -r scripts/requirements.txt
umask 077
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scripts /tmp/dbb-pilot-venv/bin/python -m private_pilot.restore_drill
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scripts /tmp/dbb-pilot-venv/bin/python -m unittest discover -s scripts/tests -p 'test_private_pilot_restore.py'
```

A successful run reports `stores_restored=2`, `integrity_checks=2`, `cross_store_links_checked=1` and `tamper_rejected=true`. No provider request, outbound service, accounts, keys, cloud volumes, or listener is needed.

## Dormant deployment configuration

The two templates are review artifacts under `scripts/private_pilot/deployment/`, outside the public build. Review them with an approved host image before installation. Nothing in the repository installs or enables them.

| Stage | Prepared configuration | Acceptance gates before use |
| --- | --- | --- |
| Local synthetic restore unit | `dbb-synthetic-restore.service` is an explicit one-shot command. It calls the local drill on a private scratch mount. It has no install target, timer or private-source adapter. The profile restricts network, address families, devices, home access, writes, process count, memory and duration. | Use a separately approved service identity, reviewed Python and GnuPG, verified encrypted mount at `/srv/dbb-synthetic`, and a mode-0700 worker-owned scratch directory. The unit checks that the mount exists. Confirm device or provider encryption independently, along with encrypted swap or disabled swap. |
| Synthetic TLS health endpoint | `https-health-only.conf.example` is an Nginx server-block example with a fixed loopback address, TLS 1.2 or 1.3, an exact health route, no-store headers and a default denial for other paths. It contains no Studio upstream and no certificate material. | Obtain separate approval for any listener, local trust anchor and certificate. The approved host must pass Nginx configuration validation and a verified certificate-chain and hostname check. Test unwanted methods, wrong Host, unrelated routes, stale certificates and attempts to reach it beyond loopback. |
| HTTPS Studio owner access | Future restricted ingress with a reviewed HTTPS identity broker or private proxy, MFA, a fixed owner allowlist, explicit revocation and no direct app exposure. | Studio currently validates a loopback HTTP origin. Its development cookie lacks the production Secure attribute. Prove trusted-origin propagation, strip untrusted forwarded identity headers, and test CSRF, session rotation and revocation, cookie flags and direct backend bypass on an approved synthetic host. Keep the app out of the proxy until these controls are implemented and verified. |

The Nginx example accepts a reviewed certificate only from its eventual private host path. It does not configure certificate issuance, identity, authentication, access rules beyond loopback, automatic redirects, or a public hostname. Check broader host policy for other server blocks sharing the listener and for sensitive request logging. Never point this pilot configuration at private data or a public release credential.

For a future approved HTTPS acceptance check, use a validating client with the reviewed trust anchor and explicit loopback resolution. A successful TLS handshake and health response alone establish no owner identity. Do not disable certificate checking to make a fixture pass.

## Encrypted storage, backups and disaster recovery

1. Approve the provider, region and data residency before allocating anything. Identify the private persistent disk, worker scratch, SQLite journals, and private backup destination separately. Verify encryption at rest for every volume or temporary storage backing sensitive bytes, and TLS in transit. Require an owner-only service directory outside the Git checkout. Separate runtime and backup roles.
2. Before enabling intake, approve the backup key custody and rotation policy, restore role, off-host destination, object retention, and recovery access. Plan a separate key from processing. A private object service can store encrypted immutable versions or approved retention-protected copies. Keep credentials in managed approved facilities. Use no production secret in sample configuration, logs, CI or a release package.
3. Quiesce both registry and Studio writers together before a consistent group backup until a cross-store snapshot protocol exists. Use SQLite backup or an approved consistent mechanism for each store, so WAL state cannot be omitted. Authenticate the group and its revision linkage before any restore goes live. Keep its metadata private. Baseline planning targets are 24 hours of data loss and one business day to recover. Approve these objectives and measure them against actual synthetic recovery.
4. Restore into a new, isolated encrypted location from a known-good backup. Check encrypted envelope integrity, per-store hashes, SQLite integrity, row and relationship checks, and exact revisions. Inspect owner authorization, held or unclassified records, and review ancestry before reopening to any intake. Exercise deliberately corrupt backup, unknown schema version, missing file, unavailable key and expired lease. Treat each failure as a hold.
5. Before promoting any recovery system, fence the old writer to avoid concurrent scheduling. Record the chosen backup and last verified workload state in an approved private audit trail. During activation preserve the old disks and last known-good backup, subject to retention rights. After testing, revoke test access and clean synthetic data. Keep Drive, AI inference, scheduling and publication separately disabled unless explicitly authorized.

The current local exercise checks SQLite data integrity and encrypted package tampering. It does not verify a provider volume's encryption, TLS termination, identity broker, key management, off-host retention, measured RPO/RTO or host-level isolation. Treat those as required evidence from a separately approved synthetic host, before original data or production access.

## Hosting options and planning costs

These figures are USD/month estimates with light traffic and modest backup retention, not verified carrier or provider quotes. Recheck actual region, CPU allocation, data residency, egress, IP addressing, NAT, key service and storage before any invoice or provisioning.

| Candidate | Pilot assumption | Planning range |
| --- | --- | --- |
| Local existing Linux VM | 1–2 vCPUs, 2 GiB, 20 GiB protected scratch; operator-triggered synthetic rehearsal only | No incremental cloud invoice; local hardware cost varies |
| Managed-cloud encrypted VM with private backups | 2 exposed vCPUs, 4 GiB RAM, 40 GiB disk, limited egress and small restore group | USD 32–40 |
| Same cloud with bounded recurring media workload | 2 sustained vCPUs, 8 GiB RAM, approximately 80 GiB plus backups | USD 63–78 |
| Lower-cost private VPS | 2–4 vCPUs, 4–8 GiB, small attached storage and backup budget | USD 12–30, pending verification of region, isolation, keyless Drive identity and restore |
| Free compute entitlement | Quota, architecture, region, transfer and reclaim risk depend on current provider terms | Potential USD 0 compute only, with storage, IPv4, traffic and other extras unquoted |

Start with a local synthetic gate. If an approved review needs cloud host evidence, prefer the C.7 single-worker private VM and get a dated quote before provisioning. Postgres and larger worker tiers require measured contention or workload demand. Exact calculation inputs, caveats and alternative providers remain in the [C.7 architecture and cost comparison](PHASE_C7.md).

## Approvals and handoff

The next decision is approval of a synthetic-only private host, its region and cost ceiling, isolated runtime, encryption and recovery roles, reviewed TLS/identity design, and safe aggregate alert destination. Before enabling owner access, prove that the privileged API denies anonymous, wrong-origin, expired and revoked sessions over verified HTTPS. Require separate approvals for private source access, any credentials, live processing or timers, and any publisher connection. Each exact public revision still requires the authenticated owner's release action through the separate publication gate. [Editorial Studio hosting readiness](EDITORIAL_STUDIO_HOSTING.md) · [Autonomous development blockers](../DEVELOPMENT_BLOCKERS.md)

## Commissioning command and acceptance evidence

Run `PYTHONPATH=scripts python -m private_pilot.commission --scratch /path/to/owner-only-scratch` in the reviewed environment. The dormant service template now invokes this combined command. It runs the original encrypted two-store restore and an independent SQLite allowance recovery drill. The second exercise restores an older synthetic budget snapshot, reconciles it against usage obtained independently of the restored file, and verifies that the exhausted budget cannot dispatch another call. It reports `budget_recovery_reconciled=true` alongside the existing aggregate checks. The budget snapshot is temporary synthetic data and is separate from the encrypted two-store recovery archive.

For an approved cloud commissioning run, record the exact checkout, provider and region, cost ceiling, host configuration review, service isolation, encrypted storage evidence, TLS checks and the command's fixed aggregate results. Run through the dormant restore unit only after approving the service identity, mount and host. Keep production integrations disabled. Google identity and Drive, production inference, schedules and the publishing destination require their own activation decisions. A production allowance recovery requires an independently authenticated usage floor, or inference stays disabled.
