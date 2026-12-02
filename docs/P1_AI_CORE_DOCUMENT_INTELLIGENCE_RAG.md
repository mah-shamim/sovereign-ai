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

Upload is multipart/form-data with title and file fields. Maximum file size is 12 MiB. PDF extraction is limited to 500 pages. Scanned PDFs return 422; OCR is not enabled in this increment.

## Upgrade

The database container now uses pgvector/pgvector:pg16. Back up the existing pgdata volume before upgrade. Then run:

    docker compose build api
    docker compose up -d db ollama
    docker compose run --rm api alembic upgrade head
    docker compose up -d --build api

## Security limits

RAG queries are tenant-filtered and additionally protected by PostgreSQL RLS. Retrieved content is untrusted input, separated from system instructions. Traces store hashes and source chunk IDs, not raw prompts/answers.

Current document access is tenant-wide for users granted the relevant permissions; per-document and department ACLs are not implemented. Original binary files are not retained; extracted text/chunks are stored in PostgreSQL. Antivirus scanning, OCR, image/table extraction, asynchronous queues, object storage, DLP, retention automation and human approval of prompts remain future work. This is a development increment, not production certification for regulated financial data.
