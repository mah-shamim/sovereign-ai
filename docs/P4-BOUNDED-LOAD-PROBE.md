# P4 bounded synthetic load probe

This repository includes a deliberately small, dependency-free HTTP GET probe for local demo/staging validation.

## Run

Start the demo stack first, then from the repository root:

```bash
python tools/synthetic_load.py --url http://127.0.0.1:8000/health --concurrency 5 --duration 10 --max-requests 100
```

The probe reports request count, HTTP status counts, errors and basic latency percentiles. It reads at most 4 KiB from each response and does not persist response bodies.

## Safety limits

- Only plain HTTP loopback targets are accepted: `localhost`, `127.0.0.1`, and `::1`.
- Redirects are not followed, preventing a loopback URL from redirecting the client to a remote host.
- Hard caps: concurrency 20, duration 60 seconds, 1,000 requests total, and 5-second per-request timeout.
- GET only; no authentication headers, request bodies, mutations, payment routes, or customer data.
- No external host, LAN host, HTTPS endpoint, or production target is accepted.

## Interpretation

This is a smoke/load harness, not a benchmark certification. A result is specific to the local machine, Docker resource limits, synthetic endpoint, and test window. It does not establish institutional throughput, availability, RPO/RTO, failover, chaos-resilience, or production SLOs. Run larger controlled tests only in an explicitly authorized isolated environment with agreed traffic budgets and monitoring.
