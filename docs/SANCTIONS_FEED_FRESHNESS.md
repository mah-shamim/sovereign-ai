# Sanctions feed freshness monitoring

## Operational meaning

The API evaluates the age of the latest imported snapshot using its retrieval timestamp
(`metadata.retrieval.downloaded_at`, introduced with snapshot retrieval provenance).
For older snapshots it falls back to the database `fetched_at` value. This fallback is
the import/fetch time recorded by the database and must not be represented as the
publisher's content-update time.

The initial review windows are operational defaults, not publisher SLAs or legal
validity periods:

| Source | Review window |
|---|---:|
| UN_SC_CONSOLIDATED, OFAC_SDN, OFAC_NON_SDN_ENHANCED, UK_SANCTIONS | 72 hours |
| EU_FINANCIAL, CA_AUTONOMOUS, AU_CONSOLIDATED | 168 hours |
| Other/unlisted source IDs | 168 hours |

A snapshot is `fresh` while within its review window, `stale` when older,
`unknown` when its timestamp is missing/invalid, or `never_imported` when no
snapshot exists. Unknown and never-imported states are treated as stale warnings.

## Safety and limitations

- Freshness means only that a snapshot was retrieved/imported recently. It does not
  prove that the publisher changed or reviewed its data recently.
- ETag and Last-Modified remain untrusted publisher metadata. Payload SHA-256
  identifies bytes; it does not authenticate the publisher.
- The freshness state is advisory and visible to operators and screening callers.
  It does not activate sources, block transactions, freeze assets, or make legal
  determinations.
- No background scheduler, notification delivery, or automatic retry worker is
  introduced in this increment. Operators must monitor the API and arrange alert
  delivery through an approved monitoring system.
- Review windows should be tuned only with documented publisher cadence and
  compliance-owner approval. Do not treat these defaults as regulatory deadlines.
