import logging
from typing import Any, Dict, List
from elasticsearch import AsyncElasticsearch

from app.config import settings

logger = logging.getLogger(__name__)


class ElasticsearchStore:
    def __init__(self):
        self.client = AsyncElasticsearch(settings.elasticsearch_url)
        self.index_name = settings.elasticsearch_index
        self.available = True

    async def ensure_index(self) -> None:
        try:
            exists = await self.client.indices.exists(index=self.index_name)
            if exists:
                return
            mapping = {
                "settings": {
                    "number_of_shards": 1,
                    "number_of_replicas": 0,
                },
                "mappings": {
                    "properties": {
                        "doc_id": {"type": "long"},
                        "url": {"type": "keyword"},
                        "domain": {"type": "keyword"},
                        "title": {"type": "text", "analyzer": "standard"},
                        "content_text": {"type": "text", "analyzer": "standard"},
                        "content_digest": {"type": "keyword"},
                        "embedding": {
                            "type": "dense_vector",
                            "dims": settings.embedding_dim,
                            "index": True,
                            "similarity": "cosine",
                        },
                    }
                },
            }
            await self.client.indices.create(index=self.index_name, body=mapping)
            logger.info("Created Elasticsearch index %s", self.index_name)
        except Exception as exc:
            self.available = False
            logger.warning("Elasticsearch unavailable during ensure_index: %s", exc)

    async def index_document(
        self,
        doc_id: int,
        url: str,
        domain: str,
        title: str,
        content_text: str,
        content_digest: str,
        embedding: List[float],
    ) -> None:
        if not self.available:
            return
        try:
            body = {
                "doc_id": doc_id,
                "url": url,
                "domain": domain,
                "title": title,
                "content_text": content_text,
                "content_digest": content_digest,
                "embedding": embedding,
            }
            await self.client.index(
                index=self.index_name,
                id=str(doc_id),
                document=body,
                refresh="wait_for",
            )
        except Exception as exc:
            self.available = False
            logger.warning("Elasticsearch unavailable during index_document: %s", exc)

    async def hybrid_search(
        self,
        query: str,
        query_vector: List[float],
        top_k: int = 10,
        semantic_weight: float = 0.65,
    ) -> List[Dict[str, Any]]:
        if not self.available:
            return []
        try:
            lexical_weight = max(0.0, 1.0 - semantic_weight)
            body = {
                "size": top_k,
                "query": {
                    "multi_match": {
                        "query": query,
                        "fields": ["title^3", "content_text"],
                        "fuzziness": "AUTO",
                        "boost": lexical_weight if lexical_weight > 0 else 0.01,
                    }
                },
                "knn": {
                    "field": "embedding",
                    "query_vector": query_vector,
                    "k": max(top_k * 2, 10),
                    "num_candidates": max(top_k * 5, 25),
                    "boost": semantic_weight if semantic_weight > 0 else 0.01,
                },
                "highlight": {
                    "fields": {
                        "content_text": {"fragment_size": 180, "number_of_fragments": 2}
                    }
                },
            }
            resp = await self.client.search(index=self.index_name, body=body)
            hits = []
            for h in resp["hits"]["hits"]:
                src = h["_source"]
                highlights = h.get("highlight", {}).get("content_text", [])
                snippet = " ... ".join(highlights) if highlights else src["content_text"][:240] + "..."
                hits.append(
                    {
                        "doc_id": int(src["doc_id"]),
                        "url": src["url"],
                        "domain": src["domain"],
                        "title": src["title"],
                        "snippet": snippet,
                        "es_score": float(h["_score"]),
                        "content_digest": src["content_digest"],
                    }
                )
            return hits
        except Exception as exc:
            self.available = False
            logger.warning("Elasticsearch unavailable during hybrid_search: %s", exc)
            return []

    async def close(self) -> None:
        try:
            await self.client.close()
        except Exception:
            pass
