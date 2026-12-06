# P4: Optional Prometheus monitoring baseline

This optional profile scrapes the API's existing `/metrics` endpoint and
evaluates three starter alerts: API scrape failure, sustained 5xx ratio, and
high mean request duration. It is not enabled by the default Compose stack.

## Start

From the repository root, with the demo or regular Compose environment already
configured:

```bash
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo --profile monitoring up -d prometheus
```

For a regular deployment, replace `.env.demo` with the approved environment
file and omit the demo overlay/profile. Prometheus is bound to
`127.0.0.1:9090`; do not expose it publicly without authentication, network
controls and TLS termination.

Open `http://127.0.0.1:9090/targets` to confirm the API target is UP and
`http://127.0.0.1:9090/alerts` to inspect alert states.

## Alert semantics and limitations

- `SovereignAPIUnreachable`: scrape target down for two minutes.
- `SovereignAPIHigh5xxRate`: 5xx ratio above 5% for five minutes, gated by
  more than 20 observed requests.
- `SovereignAPIHighMeanRequestDuration`: mean request duration above two
  seconds for ten minutes, gated by more than 20 requests.

The application currently exports request counts and duration sums, not
histogram buckets. Therefore the duration alert is a **mean**, not p95/p99.
Metrics are in-process counters and reset on API restart; this is a starter
operational signal, not durable accounting or a contractual SLO. The metrics
labels intentionally exclude tenant IDs, user IDs, raw paths, query strings,
headers and request bodies.

No Alertmanager receiver, paging destination, on-call rotation, or notification
delivery is configured by this baseline. Configure and test those under the
institution's approved incident-response process. Do not treat an alert rule
file as proof of monitored production operations, availability, or RTO/RPO.
