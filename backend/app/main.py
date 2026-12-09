import logging
import time
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.cpp_bridge import CppVectorEngine
from app.crawler import WebCrawler, compute_crypto_agile_digest
from app.database import CanonicalDocument, get_db, init_db
from app.embeddings import SemanticEmbedder
from app.es_store import ElasticsearchStore
from app.schemas import (
    CrawlRequest,
    CrawlResponse,
    IngestDocumentRequest,
    SearchRequest,
    SearchResponse,
    SearchResultItem,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("smart-search")

embedder = SemanticEmbedder(dim=settings.embedding_dim)
cpp_engine = CppVectorEngine(lib_path=settings.vectorcore_lib_path, dimension=settings.embedding_dim)
es_store = ElasticsearchStore()
crawler = WebCrawler()


async def warm_cpp_vector_index(db: AsyncSession) -> None:
    stmt = select(CanonicalDocument).order_by(CanonicalDocument.id.asc())
    rows = (await db.execute(stmt)).scalars().all()
    for doc in rows:
        vec = embedder.encode(f"{doc.title} {doc.content_text}")
        cpp_engine.upsert(doc.id, vec)
    logger.info("Warmed C++ VectorCore index with %d canonical documents", len(rows))


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await es_store.ensure_index()
    from app.database import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        await warm_cpp_vector_index(session)
    yield
    await es_store.close()


app = FastAPI(
    title="Smart Search Engine API",
    version="1.0.0",
    description="Hybrid Lexical + Semantic Search Engine (Python + C++20 SIMD + Elasticsearch + PostgreSQL)",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.allowed_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if settings.api_key and x_api_key != settings.api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing X-API-Key")


async def _upsert_document(
    db: AsyncSession, url: str, domain: str, title: str, content_text: str, digest: str
) -> CanonicalDocument:
    stmt = select(CanonicalDocument).where(CanonicalDocument.url == url)
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing:
        existing.title = title
        existing.content_text = content_text
        existing.content_digest = digest
        existing.embedding_model_id = embedder.model_id
        doc = existing
    else:
        doc = CanonicalDocument(
            schema_version=1,
            url=url,
            domain=domain,
            title=title,
            content_text=content_text,
            content_digest=digest,
            embedding_model_id=embedder.model_id,
        )
        db.add(doc)
    await db.commit()
    await db.refresh(doc)

    vec = embedder.encode(f"{doc.title} {doc.content_text}")
    cpp_engine.upsert(doc.id, vec)
    await es_store.index_document(
        doc_id=doc.id,
        url=doc.url,
        domain=doc.domain,
        title=doc.title,
        content_text=doc.content_text,
        content_digest=doc.content_digest,
        embedding=vec,
    )
    return doc


@app.get("/health")
async def health(db: AsyncSession = Depends(get_db)):
    total_docs = (await db.execute(select(func.count(CanonicalDocument.id)))).scalar_one()
    return {
        "status": "healthy",
        "canonical_documents": total_docs,
        "cpp_indexed_vectors": cpp_engine.size(),
        "vector_backend": cpp_engine.backend_name,
        "embedding_model": embedder.model_id,
    }


@app.post("/api/v1/crawl", response_model=CrawlResponse, dependencies=[Depends(require_api_key)])
async def crawl_website(payload: CrawlRequest, db: AsyncSession = Depends(get_db)):
    try:
        pages = await crawler.crawl(
            seed_url=str(payload.url),
            max_pages=payload.max_pages,
            same_domain_only=payload.same_domain_only,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    indexed_urls = []
    for p in pages:
        await _upsert_document(db, p.url, p.domain, p.title, p.content_text, p.content_digest)
        indexed_urls.append(p.url)

    return CrawlResponse(
        seed_url=str(payload.url),
        pages_indexed=len(indexed_urls),
        indexed_urls=indexed_urls,
    )


@app.post("/api/v1/documents", dependencies=[Depends(require_api_key)])
async def ingest_document(payload: IngestDocumentRequest, db: AsyncSession = Depends(get_db)):
    parsed = urlparse(payload.url)
    domain = parsed.netloc.lower() or "manual.local"
    digest = compute_crypto_agile_digest(payload.content)
    doc = await _upsert_document(db, payload.url, domain, payload.title, payload.content, digest)
    return {"doc_id": doc.id, "url": doc.url, "content_digest": doc.content_digest}


@app.post("/api/v1/search", response_model=SearchResponse)
async def semantic_search(payload: SearchRequest, db: AsyncSession = Depends(get_db)):
    t0 = time.perf_counter()
    q_vec = embedder.encode(payload.query)

    # 1. Fast C++20 SIMD exact cosine similarity pass
    cpp_hits = dict(cpp_engine.search(q_vec, top_k=max(payload.top_k * 2, 20)))

    # 2. Elasticsearch BM25 + kNN hybrid pass
    es_hits = await es_store.hybrid_search(
        query=payload.query,
        query_vector=q_vec,
        top_k=max(payload.top_k * 2, 20),
        semantic_weight=payload.semantic_weight,
    )

    merged: dict[int, SearchResultItem] = {}
    max_es = max((h["es_score"] for h in es_hits), default=1.0) or 1.0

    for h in es_hits:
        doc_id = h["doc_id"]
        sem_score = max(0.0, cpp_hits.get(doc_id, 0.0))
        lex_norm = min(1.0, h["es_score"] / max_es)
        hybrid = payload.semantic_weight * sem_score + (1.0 - payload.semantic_weight) * lex_norm
        merged[doc_id] = SearchResultItem(
            doc_id=doc_id,
            url=h["url"],
            domain=h["domain"],
            title=h["title"],
            snippet=h["snippet"],
            hybrid_score=round(hybrid, 4),
            semantic_score=round(sem_score, 4),
            lexical_score=round(lex_norm, 4),
            content_digest=h["content_digest"],
        )

    # Include pure semantic matches surfaced by C++ engine that BM25 missed
    missing_ids = [did for did in cpp_hits if did not in merged]
    if missing_ids:
        rows = (
            await db.execute(select(CanonicalDocument).where(CanonicalDocument.id.in_(missing_ids)))
        ).scalars().all()
        for doc in rows:
            sem_score = max(0.0, cpp_hits.get(doc.id, 0.0))
            hybrid = payload.semantic_weight * sem_score
            merged[doc.id] = SearchResultItem(
                doc_id=doc.id,
                url=doc.url,
                domain=doc.domain,
                title=doc.title,
                snippet=doc.content_text[:240] + "...",
                hybrid_score=round(hybrid, 4),
                semantic_score=round(sem_score, 4),
                lexical_score=0.0,
                content_digest=doc.content_digest,
            )

    ranked = sorted(merged.values(), key=lambda x: x.hybrid_score, reverse=True)[: payload.top_k]
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return SearchResponse(
        query=payload.query,
        total_returned=len(ranked),
        latency_ms=elapsed_ms,
        vector_backend=cpp_engine.backend_name,
        results=ranked,
    )
