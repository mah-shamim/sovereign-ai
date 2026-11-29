# Architecture

## Components
1. Nuxt browser console: user interface only; never stores financial records as an authority.
2. FastAPI adapter: validation, authentication dependency, authorization and routing.
3. Core Python domain services: deterministic rules and AI orchestration.
4. PostgreSQL: tenant, identity, document, alert and audit metadata.
5. Ollama: private model inference over an internal Docker network.

## Multi-institution model
Every authenticated token carries a tenant identifier. Tenant-scoped queries must include that identifier. The starter seeds one tenant and does not implement self-service tenant creation. For production, use a separate platform control plane, institution-specific admin boundaries, PostgreSQL row-level security, tenant-specific encryption keys, and tests proving cross-tenant denial.

## AI request flow
Browser -> API bearer authentication -> tenant document retrieval -> prompt with untrusted-context boundary -> local Ollama -> answer + grounding document titles -> audit event.

The starter concatenates the latest five documents. Production retrieval should use access-controlled chunking, metadata filters, embeddings, vector search, citations, document versioning and evaluation.
