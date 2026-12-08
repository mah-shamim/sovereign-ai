# P4: Optional Prometheus monitoring baseline

This optional profile scrapes the API's authenticated `/metrics` endpoint and
evaluates three starter alerts: API scrape failure, sustained 5xx ratio, and
high p95 request duration. It is not enabled by the default Compose stack.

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
- `SovereignAPIHighP95RequestDuration`: estimated p95 above two seconds for
  ten minutes, gated by more than 20 observed requests.

The API emits a fixed-bucket Prometheus histogram with finite boundaries from
5ms through 10s and a mandatory +Inf bucket. Labels are restricted to HTTP
method, matched route template and status code. Tenant IDs, user IDs, raw
paths, query strings, headers and request bodies are never labels. Histogram
quantiles are estimates from these buckets, not exact per-request percentiles.

The in-process collector also caps distinct method/route/status series at 512.
Additional unseen combinations are aggregated into one fixed overflow series;
invalid, negative, NaN and infinite request durations are rejected rather than
corrupting histogram sums. This bounds application memory even if a middleware
caller accidentally supplies attacker-controlled route labels.

Metrics remain in-process counters and reset on API restart; this is an
operational signal, not durable accounting or a contractual SLO. No
Alertmanager receiver, paging destination, on-call rotation, or notification
delivery is configured by this baseline. Configure and test those under the
institution's approved incident-response process. Do not treat alert rules as
proof of monitored production operations, availability, or RTO/RPO.
