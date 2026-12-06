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
