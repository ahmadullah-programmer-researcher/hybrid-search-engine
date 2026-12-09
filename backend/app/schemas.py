from typing import List, Optional
from pydantic import BaseModel, Field, HttpUrl


class CrawlRequest(BaseModel):
    url: HttpUrl
    max_pages: int = Field(default=5, ge=1, le=25)
    same_domain_only: bool = True


class IngestDocumentRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=2048)
    title: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=20, max_length=100000)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    top_k: int = Field(default=10, ge=1, le=50)
    semantic_weight: float = Field(default=0.65, ge=0.0, le=1.0)


class SearchResultItem(BaseModel):
    doc_id: int
    url: str
    domain: str
    title: str
    snippet: str
    hybrid_score: float
    semantic_score: float
    lexical_score: float
    content_digest: str


class SearchResponse(BaseModel):
    query: str
    total_returned: int
    latency_ms: float
    vector_backend: str
    results: List[SearchResultItem]


class CrawlResponse(BaseModel):
    seed_url: str
    pages_indexed: int
    indexed_urls: List[str]
