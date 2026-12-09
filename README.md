# Smart Search Engine

**A hybrid lexical and semantic web search engine engineered for 100-year data durability, cryptographic agility, and cloud-native horizontal scalability.**

Smart Search Engine crawls public websites safely, extracts and canonically archives content in PostgreSQL, generates semantic embeddings, indexes documents across both **Elasticsearch** (BM25 + dense vector kNN) and a custom **C++20 SIMD Vector Engine** (`libvectorcore`), and serves low-latency hybrid search through a **FastAPI** backend and **React + TypeScript** interface.

---

## Table of Contents

1. [System Architecture](#system-architecture)
2. [100-Year Security & Scalability Pillars](#100-year-security--scalability-pillars)
3. [Technology Stack](#technology-stack)
4. [Repository Structure](#repository-structure)
5. [Quick Start (Local Docker Compose)](#quick-start-local-docker-compose)
6. [Configuration & Environment Variables](#configuration--environment-variables)
7. [API Reference](#api-reference)
8. [Building & Testing Components Individually](#building--testing-components-individually)
9. [Kubernetes Deployment](#kubernetes-deployment)
10. [Google Cloud Platform (GCP) Deployment](#google-cloud-platform-gcp-deployment)
11. [Security Threat Model & Controls](#security-threat-model--controls)
12. [Long-Term Maintenance & Disaster Recovery](#long-term-maintenance--disaster-recovery)

---

## System Architecture

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                           React + TypeScript UI                             │
│         Hybrid Weight Tuner • Search Telemetry • Authenticated Crawler      │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ HTTPS / JSON
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                        FastAPI Backend (Python 3.12)                        │
│  ┌─────────────────────┐  ┌──────────────────────┐  ┌────────────────────┐  │
│  │  SSRF-Safe Async    │  │  Semantic Embedder   │  │  Hybrid Ranker     │  │
│  │  Web Crawler        │  │  (Concept + Subword) │  │  (Score Fusion)    │  │
│  └──────────┬──────────┘  └──────────┬───────────┘  └───────┬──────┬─────┘  │
└─────────────┼────────────────────────┼──────────────────────┼──────┼────────┘
              │                        │                      │      │
              │                        │ Zero-Copy C ABI      │      │
              │                        ▼                      │      │
              │             ┌──────────────────────┐          │      │
              │             │  C++20 VectorCore    │◄─────────┘      │
              │             │  AVX2 SIMD + FMA     │                 │
              │             └──────────────────────┘                 │
              ▼                                                      ▼
┌───────────────────────────┐                          ┌──────────────────────┐
│      PostgreSQL 16        │                          │   Elasticsearch 8    │
│  Canonical Document Store │                          │  BM25 Lexical + kNN  │
│  (schema_version = 1)     │                          │  Dense Vector Index  │
└───────────────────────────┘                          └──────────────────────┘
```

### How Hybrid Retrieval Works
1. **Crawl & Sanitize (`backend/app/crawler.py`):** Validates DNS resolution against SSRF policies, checks `robots.txt`, strips non-content DOM nodes (`<script>`, `<style>`, `<nav>`, `<footer>`), and computes a versioned cryptographic content digest (`sha256:v1:<hex>`).
2. **Canonical Persistence (`backend/app/database.py`):** Writes the raw, self-describing document record into PostgreSQL (`canonical_documents`) as the single source of truth.
3. **Dual Vector + Lexical Indexing:**
   * **C++20 VectorCore (`cpp-engine/`):** L2-normalizes vectors and executes AVX2 FMA SIMD cosine similarity top-$K$ queries under a `std::shared_mutex` reader-writer lock.
   * **Elasticsearch 8 (`backend/app/es_store.py`):** Indexes full text with BM25 boosting alongside a 384-dimensional cosine `dense_vector` index and highlighted snippet generation.
4. **Hybrid Score Fusion (`backend/app/main.py`):** Combines semantic similarity ($S_{\text{sem}}$) and normalized lexical BM25 score ($S_{\text{lex}}$) using a configurable semantic weight $\alpha \in [0, 1]$:
   $$\text{Score}_{\text{hybrid}} = \alpha \cdot S_{\text{sem}} + (1 - \alpha) \cdot S_{\text{lex}}$$

---

## 100-Year Security & Scalability Pillars

| Pillar | Architectural Implementation | Why It Matters Over 100 Years |
| :--- | :--- | :--- |
| **Crypto-Agile Provenance** | Content digests use versioned envelopes (`sha256:v1:<digest>`). | Allows seamless migration to post-quantum or future hash standards (e.g., `sha3-512:v2:...`) without invalidating historical records. |
| **Decoupled Canonical State** | PostgreSQL stores schema-versioned raw text independently of search indices and ML models. | Elasticsearch clusters and embedding models can be completely replaced and rebuilt from PostgreSQL in 2040, 2075, or 2125. |
| **Zero-Dependency C ABI** | `cpp-engine` uses standard C++20 with zero external library dependencies and exposes a pure C header (`vector_core.h`). | Guarantees the core math engine compiles on any future POSIX/Windows toolchain and binds cleanly to Python, Rust, Go, or future languages. |
| **Defense-in-Depth Runtime** | Non-root container users, Kubernetes `restricted` Pod Security enforcement, default-deny `NetworkPolicy`, and SSRF IP filtering. | Prevents lateral movement, metadata-service theft, and container breakout attacks across multi-decade operations. |

---

## Technology Stack

* **Core Vector Math:** C++20, CMake, AVX2 / FMA SIMD Intrinsics, C ABI (`ctypes`)
* **Backend API & Crawler:** Python 3.12, FastAPI, Uvicorn, SQLAlchemy (Async), `asyncpg`, `httpx`, BeautifulSoup4, NumPy
* **Search & Vector Index:** Elasticsearch 8.17 (`BM25` + `dense_vector` kNN)
* **Canonical Storage:** PostgreSQL 16 (Cloud SQL in production)
* **Frontend:** React 18, TypeScript 5, Vite
* **Containers & Orchestration:** Docker (multi-stage builds), Docker Compose, Kubernetes (HPA, NetworkPolicies, PodSecurity)
* **Cloud Infrastructure:** Google Cloud Platform (GKE Autopilot, Cloud SQL, Cloud Build, Terraform)

---

## Repository Structure

```text
smart-search-engine/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py           # Environment-driven typed settings
│   │   ├── cpp_bridge.py       # Zero-copy ctypes bridge to libvectorcore.so
│   │   ├── crawler.py          # SSRF-safe, robots.txt-compliant async crawler
│   │   ├── database.py         # PostgreSQL 16 canonical schema & async session
│   │   ├── embeddings.py       # Semantic concept + subword vectorizer
│   │   ├── es_store.py         # Elasticsearch 8 hybrid BM25 + kNN client
│   │   ├── main.py             # FastAPI endpoints, startup index warmer & ranker
│   │   └── schemas.py          # Pydantic request/response contracts
│   ├── Dockerfile              # Multi-stage build (compiles C++20 + Python slim)
│   └── requirements.txt
├── cpp-engine/
│   ├── include/
│   │   └── vector_core.h       # Stable C ABI header
│   ├── src/
│   │   ├── main.cpp            # Standalone CLI self-test & benchmark binary
│   │   └── vector_core.cpp     # Thread-safe AVX2 SIMD cosine top-K engine
│   └── CMakeLists.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx             # Search UI, semantic weight slider & crawl panel
│   │   └── main.tsx
│   ├── Dockerfile              # Multi-stage Node build -> Nginx static server
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts
├── gcp/
│   ├── terraform/
│   │   └── main.tf             # GKE Autopilot + Cloud SQL PostgreSQL 16 IaC
│   └── cloudbuild.yaml         # Automated container build & push pipeline
├── k8s/
│   ├── backend-deployment.yaml # Non-root Deployment, Service & HPA (3–20 pods)
│   ├── frontend-deployment.yaml# Frontend Deployment & LoadBalancer Service
│   ├── namespace.yaml          # Restricted PodSecurity namespace
│   └── network-policy.yaml     # Default-deny ingress isolation
├── docker-compose.yml          # Full local stack (Postgres, ES, API, UI)
├── .env.example                # Template environment configuration
└── README.md
```

---

## Quick Start (Local Docker Compose)

### Prerequisites
* Docker Engine 24+ and Docker Compose v2+
* At least 4 GB of available RAM (for Elasticsearch + PostgreSQL + Backend)

### 1. Clone and Configure
```bash
cp .env.example .env
```

### 2. Build and Launch All Services
```bash
docker compose up --build
```

### 3. Access the Services
* **Search Web UI:** `http://localhost:3000`
* **Interactive API Docs (Swagger):** `http://localhost:8000/docs`
* **Health & Telemetry Endpoint:** `http://localhost:8000/health`
* **Elasticsearch Cluster:** `http://localhost:9200`

### 4. Index Your First Website or Document
Via the Web UI at `http://localhost:3000` (bottom **Crawl & Index Website** panel) or via `curl`:

```bash
curl -X POST http://localhost:8000/api/v1/documents \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-search-api-key-change-me" \
  -d '{
    "url": "https://docs.example.org/consensus",
    "title": "Fault-Tolerant Distributed Consensus",
    "content": "Replicated state machines maintain durability across node failures using quorum agreement and append-only write-ahead logs."
  }'
```

Then run a semantic query (even without exact keyword overlap):

```bash
curl -X POST http://localhost:8000/api/v1/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "how clusters survive server crashes without losing records",
    "top_k": 5,
    "semantic_weight": 0.75
  }'
```

---

## Configuration & Environment Variables

All runtime settings are managed in `backend/app/config.py` and loaded from `.env` or Kubernetes Secrets:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | `postgresql+asyncpg://search_admin:...@postgres:5432/smart_search` | Async SQLAlchemy connection string for PostgreSQL 16. |
| `ELASTICSEARCH_URL` | `http://elasticsearch:9200` | Elasticsearch 8 endpoint URL. |
| `ELASTICSEARCH_INDEX` | `documents_v1` | Target Elasticsearch index name. |
| `EMBEDDING_DIM` | `384` | Vector dimensionality (must match ES mapping and C++ index). |
| `VECTORCORE_LIB_PATH` | `/app/lib/libvectorcore.so` | Path to compiled C++20 shared library. |
| `API_KEY` | `dev-search-api-key-change-me` | Secret key required in `X-API-Key` header for `/crawl` and `/documents`. |
| `ALLOWED_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated CORS allowed origins. |
| `CRAWL_USER_AGENT` | `SmartSearchBot/1.0 (+https://example.org/bot)` | User-Agent string evaluated against target `robots.txt`. |
| `CRAWL_RATE_LIMIT_SECONDS` | `1.0` | Minimum delay between sequential HTTP requests per crawl job. |
| `MAX_CRAWL_PAGES_PER_JOB` | `25` | Hard upper bound on pages crawled per API request. |

---

## API Reference

### `GET /health`
Returns service status, PostgreSQL canonical document count, C++ indexed vector count, and active SIMD backend (`cpp20-simd` or `numpy-fallback`).

### `POST /api/v1/search`
Executes hybrid semantic + lexical retrieval.
* **Request Body:**
  ```json
  {
    "query": "distributed consensus fault tolerance",
    "top_k": 10,
    "semantic_weight": 0.65
  }
  ```
* **Response:** Returns `latency_ms`, `vector_backend`, and ranked `results` with `hybrid_score`, `semantic_score`, `lexical_score`, highlighted `snippet`, and `content_digest`.

### `POST /api/v1/crawl` *(Requires `X-API-Key`)*
Crawls a public seed URL, obeys `robots.txt`, persists pages to PostgreSQL, and updates both C++ VectorCore and Elasticsearch.
* **Request Body:**
  ```json
  {
    "url": "https://example.org",
    "max_pages": 5,
    "same_domain_only": true
  }
  ```

### `POST /api/v1/documents` *(Requires `X-API-Key`)*
Directly ingests a structured document without HTTP crawling.

---

## Building & Testing Components Individually

### C++20 VectorCore Engine
```bash
cd cpp-engine
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
./build/vectorcore_cli
```

### Python FastAPI Backend (Local Dev)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
VECTORCORE_LIB_PATH=../cpp-engine/build/libvectorcore.so uvicorn app.main:app --reload --port 8000
```

### React Frontend (Local Dev)
```bash
cd frontend
npm install
npm run dev
```

---

## Kubernetes Deployment

The `k8s/` directory provides hardened manifests ready for any conformant Kubernetes cluster:

1. **Create the restricted namespace:**
   ```bash
   kubectl apply -f k8s/namespace.yaml
   ```
2. **Create production secrets:**
   ```bash
   kubectl create secret generic smart-search-secrets \
     --namespace smart-search \
     --from-literal=DATABASE_URL="postgresql+asyncpg://USER:PASS@HOST:5432/smart_search" \
     --from-literal=ELASTICSEARCH_URL="https://YOUR_ES_HOST:9200" \
     --from-literal=API_KEY="$(openssl rand -hex 32)"
   ```
3. **Deploy backend, HPA, network policies, and frontend:**
   ```bash
   kubectl apply -f k8s/backend-deployment.yaml
   kubectl apply -f k8s/network-policy.yaml
   kubectl apply -f k8s/frontend-deployment.yaml
   ```

---

## Google Cloud Platform (GCP) Deployment

### 1. Provision GKE Autopilot & Cloud SQL PostgreSQL 16 via Terraform
```bash
cd gcp/terraform
terraform init
terraform apply -var="project_id=YOUR_GCP_PROJECT_ID" -var="region=us-central1"
```
This provisions:
* **GKE Autopilot** cluster (`smart-search-gke`) with automated node scaling and workload isolation.
* **Cloud SQL PostgreSQL 16** (`smart-search-pg`) with point-in-time recovery (PITR) enabled for century-grade data durability.

### 2. Build & Push Images via Cloud Build
```bash
gcloud builds submit --config gcp/cloudbuild.yaml .
```

---

## Security Threat Model & Controls

* **Server-Side Request Forgery (SSRF):** `is_safe_public_url()` resolves hostnames prior to fetching and blocks all loopback (`127.0.0.0/8`, `::1`), RFC1918 private networks (`10/8`, `172.16/12`, `192.168/16`), link-local addresses (`169.254.0.0/16`), and cloud metadata endpoints (`metadata.google.internal`).
* **Crawler Politeness & Abuse Prevention:** Enforces per-origin `robots.txt` rules, configurable crawl rate limits, maximum page caps, and `X-API-Key` authentication on all write/crawl routes.
* **Container & Cluster Hardening:** Backend pods run as non-root UID `1000` with `RuntimeDefault` seccomp profiles, `pod-security.kubernetes.io/enforce: restricted`, and default-deny ingress `NetworkPolicy`.

---

## Long-Term Maintenance & Disaster Recovery

1. **Rebuilding Search Indices from Canonical Storage:** If Elasticsearch is upgraded across major versions or replaced entirely, restart the backend service—`warm_cpp_vector_index()` automatically streams all rows from `canonical_documents` in PostgreSQL to reconstruct the in-memory C++ vector index, and a batch re-indexer can replay rows into any new search engine.
2. **Cryptographic & Embedding Rotation:** When upgrading `EMBEDDING_MODEL` or `EMBEDDING_DIM`, create a new versioned index (`documents_v2`), re-encode rows from `canonical_documents`, update `embedding_model_id`, and switch traffic with zero downtime.
3. **Cold-Boot Backups:** Export `canonical_documents` periodically to open, self-describing formats (Parquet / JSONL + SHA-256 manifest) stored in multi-region object storage so the corpus remains readable without specialized database software.
