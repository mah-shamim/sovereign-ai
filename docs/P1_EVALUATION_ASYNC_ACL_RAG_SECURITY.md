# P1 follow-up: Evaluation, async ingestion, document ACL and RAG security

## Evaluation
The deterministic evaluator reports expected-term recall, citation precision and required-source coverage. Use a reviewed bilingual benchmark with expected evidence and refusal cases. This is an engineering regression harness, not a validated credit/fraud model or a guarantee of factual correctness. Track model, prompt version, corpus snapshot and run timestamp alongside results when operationalizing it.

## Asynchronous ingestion
Uploads are parsed and queued by the API; a separate worker claims jobs with PostgreSQL `FOR UPDATE SKIP LOCKED`, embeds chunks outside the claim transaction, and persists chunks/status in a tenant-scoped transaction. Failures retry with exponential backoff (maximum attempts configured per job); terminal failures are visible in document status. Run one or more worker replicas using the same database and Ollama service.

## Document ACL
Each document has a creator-owned access grant. Additional user or role principals receive read/write/admin grants. Every list, detail, retrieval and job-status query must enforce ACL in addition to tenant RLS. Deny by default. Never infer access from a document ID or from tenant membership alone. ACL administration requires `documents.acl.manage`.

## RAG security test plan
- Cross-tenant retrieval returns no rows even if IDs are guessed.
- Same-tenant user without a document grant cannot read, search or retrieve it.
- User/role grants allow only the assigned permission.
- Prompt-injection strings in retrieved passages are treated as quoted evidence, not system instructions.
- Invalid citations and unsupported answers are flagged by evaluation.
- Upload size/type/parser limits and worker retry/terminal-failure behavior are regression-tested.
- Verify runtime role is non-superuser and NOBYPASSRLS in PostgreSQL integration tests.

## Operational limits
No malware scanning, OCR, object storage, DLP, automated retention, external evaluation judge, or certified financial risk model is included. The queue stores only document references; the worker reads extracted text from the tenant-scoped document row. Configure encrypted database backups, queue monitoring, dead-letter review and retention before regulated production use.
