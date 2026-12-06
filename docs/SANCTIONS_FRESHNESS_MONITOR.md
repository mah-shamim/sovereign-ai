# Periodic sanctions freshness monitor

The `sanctions-freshness-monitor` Compose service runs a read-only check every
six hours by default. It uses the application database URL, which has SELECT-only
access to shared sanctions snapshots, and emits one structured JSON report per
poll to container stdout.

## Operations

```bash
docker compose logs --since=24h sanctions-freshness-monitor
docker compose exec api python -m app.scripts.sanctions_freshness_monitor --once
```

Set `SANCTIONS_FRESHNESS_INTERVAL_SECONDS` to an integer from 60 through 604800.
The monitor reports every registered source, including sources that have never
been imported, and warns for stale, unknown, missing, or latest-non-active snapshots.
Configure the deployment's existing log collector/alerting platform to alert on
`stale_source_count > 0` or `sanctions_freshness_monitor_failed`.

## Boundaries

- This worker is read-only: it does not fetch feeds, retry imports, activate snapshots,
  or modify records.
- A stale warning is based on retrieval/import age, not publisher update time or
  legal validity.
- Retrieval failures before a snapshot is stored are not yet represented as durable
  attempt records; this monitor reports their operational symptom (stale/missing data),
  not the underlying HTTP failure reason.
- No outbound webhook is configured by this worker. Log forwarding and alert routing
  remain deployment-owned.
- No screening or transaction is blocked, and no assets/accounts are frozen.


## Bounded retrieval retry policy

The official-source fetch CLI retries only transient network failures and HTTP
status codes 429, 500, 502, 503, and 504. It does not retry permanent HTTP errors
(for example 403/404), redirect-host policy violations, empty/oversized payloads,
or parser/schema validation failures. The default is three attempts with
exponential delays of 2 and 4 seconds, capped at 30 seconds.

Configure with `SANCTIONS_FETCH_MAX_ATTEMPTS`,
`SANCTIONS_FETCH_BASE_DELAY_SECONDS`, and `SANCTIONS_FETCH_MAX_DELAY_SECONDS`,
or the corresponding CLI flags. Bounds are deliberately restricted to 1–5
attempts, 1–60 seconds base delay, and a 300-second maximum delay.

Retries are limited to idempotent GET retrieval. The importer is a separate
explicit operation and is never automatically invoked by a retry. A successful
download is still only a candidate snapshot: existing validation and importer
gates remain authoritative. The fetcher writes to a temporary file and atomically
replaces the requested output only after download and parsing succeed, preserving
an existing output file on failure.

This is bounded client-side retry, not durable attempt history or a background
scheduler. Failed attempts are not yet persisted to the database; use the
freshness monitor to identify stale/missing snapshots and container logs to
inspect the fetch command failure.
