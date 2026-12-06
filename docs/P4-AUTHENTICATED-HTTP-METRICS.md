# P4 — Authenticated, low-cardinality HTTP metrics

The API exposes an opt-in Prometheus text endpoint at `GET /metrics`.

## Enable

Set `METRICS_BEARER_TOKEN` to a randomly generated secret (at least 32 random
bytes, stored in the deployment secret manager). Restart the API. Scrapers must
send `Authorization: Bearer <token>`. If the setting is empty, the endpoint
returns 404. A wrong or missing token returns 401.

Do not commit the token, put it in a URL, or expose it in dashboards. Restrict
scraper network access at the firewall/service-mesh layer as well; bearer
authentication is not a substitute for network isolation. Use TLS between
scraper and API when traffic crosses a host boundary.

## Metrics and privacy

- `sovereign_http_requests_total`: request counter by HTTP method, matched
  framework route template and status.
- `sovereign_http_request_duration_seconds_sum`: cumulative request duration
  by the same bounded labels.

The scrape endpoint is excluded. Raw URL paths, query strings, request/response
bodies, headers, tenant IDs, account IDs, user IDs, emails and other customer
content are never labels or metric values. Route labels are templates such as
`/api/v1/accounts/{account_id}`, not concrete identifiers.

These are process-local counters and reset on restart. They are not a durable
audit log, billing record, distributed aggregation, latency histogram, SLO,
alerting configuration or capacity certification. Run multiple replicas with
Prometheus scraping each replica (or use an approved metrics gateway) and
define institution-specific retention and access controls before production.
