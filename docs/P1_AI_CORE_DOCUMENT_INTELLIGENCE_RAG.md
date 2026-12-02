# P1 — AI Core, Document Intelligence and Private RAG

## Delivered vertical slice

- Local Ollama provider adapter, model inventory and health checks.
- Immutable tenant-versioned prompt templates.
- PDF text-layer, DOCX, UTF-8 TXT and Markdown ingestion.
- Bounded text extraction, overlapping chunks and 768-dimensional embeddings.
- pgvector cosine similarity search with PostgreSQL RLS for chunks, prompt templates and AI execution traces.
- Tenant-scoped retrieval, source references and hashed execution traces.
- Audit events for prompt changes, ingestion, search and generated answers.

## Configuration

Add OLLAMA_EMBEDDING_MODEL=nomic-embed-text to .env. Keep OLLAMA_MODEL set to your local chat model. Pull both models:

    docker compose exec ollama ollama pull qwen2.5:3b
    docker compose exec ollama ollama pull nomic-embed-text

The embedding model must return exactly 768 dimensions. Changing the embedding model/dimension requires a migration and complete re-index.

## API

All endpoints use /api/v1 and require P0 bearer authentication.

| Method | Endpoint | Permission |
|---|---|---|
| GET | /ai/core/health | ai.models.read |
| GET | /ai/core/models | ai.models.read |
| GET | /ai/core/prompts | ai.prompts.read |
| POST | /ai/core/prompts | ai.prompts.write |
| POST | /documents/upload | documents.upload |
| GET | /documents | documents.read |
| GET | /documents/{id} | documents.read |
| POST | /knowledge/search | knowledge.search |
| POST | /ai/ask | ai.chat |
| GET | /documents/{id}/jobs | documents.jobs.read |
| POST | /documents/{id}/acl | documents.acl.manage |
| DELETE | /documents/{id}/acl | documents.acl.manage |
| POST | /ai/evaluations/run | ai.evaluations.run |

Upload is multipart/form-data with title and file fields and returns HTTP 202 with document_id/job_id. Maximum file size is 12 MiB. PDF extraction is limited to 500 pages. Scanned PDFs return 422; OCR is not enabled. The document-worker asynchronously embeds queued content; poll GET /documents/{id}/jobs or the document processing_status.

## Upgrade

The database container now uses pgvector/pgvector:pg16. Back up the existing pgdata volume before upgrade. Then run:

    docker compose build api
    docker compose up -d db ollama
    docker compose run --rm api alembic upgrade head
    docker compose up -d --build api document-worker

## Security limits

RAG queries are tenant-filtered and additionally protected by PostgreSQL RLS. Retrieved content is untrusted input, separated from system instructions. Traces store hashes and source chunk IDs, not raw prompts/answers.

Document access uses creator ownership plus explicit user/role grants (read/write/admin), enforced in API queries and tenant RLS. RAG retrieval labels retrieved passages as untrusted evidence and applies the same ACL filter before ranking. The evaluation endpoint reports deterministic expected-term recall, citation precision, required-source coverage and abstention indicators; it is a regression aid, not a validated fraud/credit model or gold-standard bilingual benchmark. The PostgreSQL worker queue uses SKIP LOCKED, retries and stale-lease recovery. Original binary files are not retained; extracted text/chunks and queued text payloads are stored in PostgreSQL. Antivirus scanning, OCR, image/table extraction, object storage, DLP, retention automation, department hierarchy, time-bound ACL grants and human approval of prompts remain future work. This is a development increment, not production certification for regulated financial data.
