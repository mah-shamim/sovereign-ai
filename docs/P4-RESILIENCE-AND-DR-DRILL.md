# P4 — load, resilience and disaster-recovery acceptance

## Safety
Run only against isolated synthetic demo infrastructure. Never direct load or chaos
traffic at a bank, MFS provider, production tenant, public API or live payment rail.
Disable all outbound payment adapters during the drill.

## Load test protocol
- Define an approved workload profile, target concurrency, duration and stop limits.
- Warm up, run baseline, ramp gradually, hold, and cool down.
- Measure request rate, p50/p95/p99 latency, error rate, saturation, queue lag,
  database pool waits and memory/CPU.
- Test tenant isolation and maker-checker under concurrent synthetic traffic.
- Stop on error budget breach, saturation threshold, unexpected external traffic,
  data integrity mismatch or any financial side effect.
- Save raw results, environment commit/image digests and test parameters.

## Failure-injection protocol
In a disposable environment, test one fault at a time: API process restart,
worker termination, PostgreSQL restart, object-store unavailability, expired
sandbox credential, delayed webhook, duplicate webhook and network timeout.
Verify bounded retries, idempotency, dead-letter handling, alerting and recovery.
No live transaction replay or automatic payment retry is permitted.

## Disaster recovery drill
1. Create a synthetic tenant dataset and encrypted backup.
2. Record backup completion time and last committed transaction sequence.
3. Isolate primary services and restore to a separate _restore_test database.
4. The restore verifier checks the current Alembic head, critical banking/model-governance tables, and FORCE RLS on the model-governance and Banker ingestion tables. Separately verify tenant row counts, ledger balance invariants, audit chain and object references.
5. Start the app against restored services in an isolated network.
6. Record actual data-loss window (RPO) and elapsed restore time (RTO).
7. Obtain independent reviewer sign-off and preserve logs/report.

## Acceptance record
Capture drill ID, operator, approver, environment, git SHA, image digests,
dataset size, concurrency, duration, p50/p95/p99, errors, queue lag, RPO, RTO,
integrity checks, deviations, remediation owner and retest date.

No RPO/RTO or resilience status may be marked accepted without executed evidence.
