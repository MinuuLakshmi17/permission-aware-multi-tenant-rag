# Permission Aware Multi Tenant RAG

> Retrieval filtered by who is asking. Every chunk carries its tenant and its access rules, the filter runs before ranking, and every query and document read is written to the audit log.

> **Try it live:** [Open the live demo](https://permission-aware-multi-tenant-rag.onrender.com)
>
> Pick a user, ask a question, and watch the filter hide what that user may not read. No setup, no key, no install.

**Stack:** Python 3.12 · FastAPI · SQLite · Prometheus · Docker

## What it does

Ask questions about documents that belong to different organisations, with the guarantee that a caller only ever sees their own tenant's data, and only the parts of it their role allows. Tenants own documents. Users belong to one tenant and hold a role: admin, member, or viewer. Every chunk carries access metadata: the owning tenant, the roles allowed to read it, and optionally the specific users allowed to read it. Retrieval restricts the candidate set to chunks the caller may see before any ranking happens, so an inaccessible chunk never appears in a result, a citation, a score, or an answer.

Callers identify with two headers, `X-User-Id` and `X-Tenant-Id`, resolved against a user directory in SQLite. A request with no valid identity gets 401. A request that asks for another tenant's data gets 403. Every query and every document read writes an audit entry with the user, the tenant, the action, the chunks returned, the chunks filtered out, and the decision, and the audit log is append only: there is no endpoint that deletes or edits it.

The defaults are deliberately self contained: a deterministic hash embedding, a local reranker, and a local answer builder that quotes retrieved sentences. Set an OpenAI key to switch embeddings and generation to hosted models, or an Anthropic key to switch generation to Claude Sonnet. The health endpoint always reports which backend is active.

## How it works

```mermaid
flowchart LR
    H[Headers: user and tenant] --> I[Resolve identity]
    I --> F[Filter chunks by tenant, role, and user]
    Q[Question] --> F
    F --> D[Dense retrieval]
    F --> B[BM25]
    D --> R[Reciprocal rank fusion]
    B --> R
    R --> RR[Reranker]
    RR --> A[Answer with citations]
    A --> AU[Audit entry]
    F --> AU
```

## Access levels

| Level | Who may read it | How it is set |
| --- | --- | --- |
| Public in tenant | Every role in the owning tenant | Empty allowed roles and allowed users |
| Role restricted | Only the named roles in the owning tenant | `allowed_roles` lists the roles |
| User restricted | Only the named users in the owning tenant | `allowed_users` lists the user ids |

A document with both a role list and a user list requires both: the caller's role must be listed and the caller's user id must be listed. The filter applies to retrieval, to the document list, and to document detail, so a restricted document is invisible through every route, not just through search.

## API reference

| Method | Endpoint | Description |
| --- | --- | --- |
| POST | `/tenants` | Create a tenant, admin role required |
| GET | `/tenants` | List all tenants |
| POST | `/users` | Create a user in the caller's tenant, admin role required |
| GET | `/users` | List users of the caller's tenant |
| GET | `/demo/users` | Public user directory for the demo page switcher |
| POST | `/documents` | Ingest a document into the caller's tenant with access rules |
| GET | `/documents` | List documents the caller may read |
| GET | `/documents/{id}` | Return one document the caller may read |
| DELETE | `/documents/{id}` | Delete a document, admin role in its tenant required |
| POST | `/query` | Ask a question, returns an answer from accessible chunks only |
| GET | `/query/history` | List past queries in the caller's tenant |
| GET | `/audit` | List audit entries for the caller's tenant, with filters |
| GET | `/stats` | Query counts, filtered out totals, and denial counts for the tenant |
| POST | `/seed` | Load the sample tenants, users, and documents |
| POST | `/evaluate` | Run the permission probe set and report the results |
| GET | `/health` | Status and the active backends |
| GET | `/metrics` | Prometheus counters and histograms |
| GET | `/` | Demo page, plain HTML with no external assets |

Every protected endpoint requires the `X-User-Id` and `X-Tenant-Id` headers. A query returns the answer, the cited chunk identifiers, the full retrieved chunks with all four scores, the count of chunks the filter removed, and the caller tenant and role. Ingestion accepts a title, content, an optional tenant id that must match the caller's tenant, optional allowed roles and allowed users, and optional per document chunk size and chunk overlap. The defaults are a chunk size of 800 characters and an overlap of 100 characters.

## Configuration

| Variable | Default | Effect |
| --- | --- | --- |
| `RAG_DATA_DIR` | `./data` | Data directory for the SQLite database |
| `RAG_CHUNK_SIZE` | `800` | Default chunk size in characters |
| `RAG_CHUNK_OVERLAP` | `100` | Default chunk overlap in characters |
| `RAG_EMBEDDING_DIM` | `384` | Hash embedding dimension |
| `RAG_RRF_K` | `60` | Reciprocal rank fusion constant |
| `RAG_TOP_K` | `5` | Default chunks returned per query |
| `RAG_RERANKER` | `local` | Reranker selection |
| `RAG_LLM_MODEL` | unset | OpenAI chat model name when a key is set |
| `OPENAI_API_KEY` | unset | Enables OpenAI embeddings and GPT 4o generation |
| `ANTHROPIC_API_KEY` | unset | Enables Claude Sonnet generation, takes priority for generation |
| `CHROMA_URL` | unset | Enables ChromaDB as the vector store |

With no keys set the health endpoint reports hash embeddings, the memory vector store, the local language model, header auth, and the tenant count. Setting an OpenAI key changes the embedding provider to OpenAI and the language model to OpenAI; setting an Anthropic key as well changes generation to Anthropic while embeddings stay with OpenAI; setting a Chroma URL changes the vector backend to Chroma.

## Evaluation

| Metric | Measured value |
| --- | --- |
| Cross tenant leaks | 0 |
| Role leaks | 0 |
| Accessible recall | 1.000 |
| Audit coverage | 1.000 |

Measured by the built in probe set of 10 probes run through the real query pipeline as the named users, over a corpus of 11 documents and 11 chunks in 2 tenants. Two probes ask for the other tenant's content and returned 0 chunks from it. Three probes ask a viewer or a member for content above their level and returned 0 chunks from the restricted documents. Five probes ask for content the caller may read and retrieved the expected chunk in every case, so accessible recall is 5 of 5. All 10 probes wrote an audit entry, so audit coverage is 10 of 10. The same measurement is available live from `POST /evaluate`.

The seed corpus includes one refund policy document with identical wording in both tenants. A probe asks a Globex member about refunds and the returned chunk belongs to Globex, which is how a cross tenant leak would be detected by content rather than by id alone.

## Run it locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python scripts/seed.py
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Then open http://localhost:8000 for the demo page, or call the API directly. Every call carries the identity headers:

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -H "X-User-Id: acme-viewer" -H "X-Tenant-Id: acme" \
  -d '{"question": "What are the salary bands?", "top_k": 5}'

curl http://localhost:8000/documents \
  -H "X-User-Id: acme-admin" -H "X-Tenant-Id: acme"

curl http://localhost:8000/audit \
  -H "X-User-Id: acme-admin" -H "X-Tenant-Id: acme"
```

## Evaluation script

```bash
.venv/bin/python scripts/evaluate.py
curl -X POST http://localhost:8000/evaluate
```

The script seeds the tenants, users, and documents if needed, runs the 10 probes through the real query pipeline, and prints the leakage counts, the accessible recall, and the audit coverage.

## Docker

```bash
docker compose up --build
```

The image installs the pinned requirements and starts uvicorn on port 8000 with the data directory mounted as a volume. Compose adds an optional ChromaDB service on port 8001; the application does not use it unless `CHROMA_URL` is set, so the stack runs fully with the defaults and no external service.

## Deploying on Render

The `render.yaml` at the repository root defines a Python web service that installs the requirements and starts uvicorn on the port Render provides. It sets `PYTHON_VERSION` to 3.12.0 and `RAG_DATA_DIR` to the project data directory. No external service is needed: with no keys set the service runs on hash embeddings, the memory vector store, the local model, and header auth, and the demo page works immediately. Optional keys can be added as environment variables in the Render dashboard to enable OpenAI or Anthropic generation.

## Demo page

The demo page at the root route is a single plain HTML page served by the FastAPI application, with no build step and no external assets. It offers a user switcher to act as any seeded user, an ingest card with role and user restriction controls, an ask card that shows the answer with citations plus a panel stating how many chunks were filtered out and why, a documents card showing only what the current user may see, and an audit log card showing the recent audit entries for the tenant. The page calls the same endpoints as any other client, with the identity headers set from the selected user.

## Tests

41 tests, all passing. Coverage: chunking behaviour including overlap and edge cases, the permission filter at every level (public, role restricted, user restricted, combined), tenant isolation in retrieval and in the document routes, 401 for missing or unknown identity, 403 for tenant mismatch and for restricted documents, audit entries written for every query and read, filtered out counts, the query endpoint from ingestion to cited answer with accessible chunks only, the evaluation endpoint with a real probe run, seed idempotency, tenant and user management, and the demo page returning HTML that calls the documents and query endpoints. Tests run against a temporary data directory, so they never touch a real corpus.

```bash
.venv/bin/python -m pytest -q
```

## Project layout

```
app/main.py             FastAPI application, endpoints, metrics, demo page
app/static/index.html   Demo page served at the root route
app/auth.py             Identity resolution from X-User-Id and X-Tenant-Id
app/permissions.py      Tenant, role, and user filtering for documents and chunks
app/config.py           Environment based configuration
app/store.py            SQLite persistence for tenants, users, documents, chunks, history, audit
app/chunking.py         Word boundary chunking with configurable size and overlap
app/embeddings.py       Deterministic hash embeddings and OpenAI embeddings
app/vector_store.py     Memory vector store and ChromaDB vector store
app/bm25.py             BM25 sparse retrieval
app/fusion.py           Reciprocal rank fusion
app/reranker.py         Local reranker and optional cross encoder reranker
app/retrieval.py        Permission filtered hybrid retrieval pipeline
app/query.py            Query pipeline with audit
app/llm.py              Local, OpenAI, and Anthropic answer generation
app/stats.py            Per tenant statistics from history and audit
app/seed_data.py        Seeded tenants, users, documents, evaluation probes
scripts/evaluate.py     Command line evaluation runner
scripts/seed.py         Command line corpus seeder
tests/                  Pytest suite, 41 tests
requirements.txt        Pinned dependencies
Dockerfile              Container image for the service
docker-compose.yml      Application service with an optional ChromaDB service
render.yaml             Render web service definition
```

## Design decisions

### Filter before ranking, not after

Filtering after ranking is the common mistake in permission aware retrieval: the restricted passages still influence scores, and a careless response can quote one. This service restricts the candidate set first, then runs dense search, BM25, fusion, and reranking over the visible chunks only. The filtered out count is measured from that same candidate set, so the number the API reports is the number the filter actually removed.

### Access metadata travels with the chunk

Every chunk carries its owning tenant, its allowed roles, and its allowed users, copied from its document at ingestion time. The filter therefore needs no join back to the document table at query time, and a chunk cannot drift out of sync with its document's rules.

### The audit log is append only

Every query and every document read writes an entry, including reads that were denied, and there is no endpoint that deletes or edits entries. The audit coverage metric in the evaluation is the share of probe queries that produced an audit entry, which the pipeline guarantees by writing the entry in the same function that answers the question.

### Defaults work with no key and no network

A retrieval system that cannot run without a paid API key is hard to try, hard to test, and hard to deploy, so the hash embedding, the local reranker, and the local answer builder are full implementations, not placeholders. Hosted providers layer on top of the same interfaces, and the default path is exercised by every test and by the demo, so it cannot quietly rot.

### Native FastAPI telemetry is disabled

The bundled telemetry crashes against the OpenTelemetry 1.46.0 API that FastAPI pulls in as a dependency, so the application turns telemetry off in the FastAPI constructor and serves Prometheus metrics separately. No OpenTelemetry package appears in the requirements file.

## Limitations

Identity here is demo grade header auth: the caller is whoever the headers name, with no password, no token, and no signature, so anyone who knows a user id can claim that identity. This service must never guard real data as it stands. A production version would replace the headers with signed tokens issued by an identity provider and would check the signature on every request.

The audit log records what the service did, not what a caller tried to do without valid headers: a request rejected with 401 for a missing or unknown identity never reaches a handler, so it is not audited. Cache entries are not part of this service: there is no semantic cache here, so repeated questions run the full pipeline again. The memory vector store rebuilds from SQLite on each retrieval, which is simple and correct at this scale but would need a persistent index for a corpus of millions of chunks. The local answer builder quotes the best matching sentences rather than composing new prose, which is precise and fully grounded, while the hosted language models compose fluent answers from the same retrieved passages. The cross encoder reranker is available behind an environment flag and requires the sentence transformers package, which is intentionally left out of the requirements to keep the default install light.
