import React, { useEffect, useState } from 'react';

interface SearchResult {
  doc_id: number;
  url: string;
  domain: string;
  title: string;
  snippet: string;
  hybrid_score: number;
  semantic_score: number;
  lexical_score: number;
  content_digest: string;
}

interface HealthInfo {
  status: string;
  canonical_documents: number;
  cpp_indexed_vectors: number;
  vector_backend: string;
}

const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

export default function App() {
  const [query, setQuery] = useState('');
  const [semanticWeight, setSemanticWeight] = useState(0.65);
  const [results, setResults] = useState<SearchResult[]>([]);
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [searchedQuery, setSearchedQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [searchError, setSearchError] = useState('');
  const [health, setHealth] = useState<HealthInfo | null>(null);

  const [showCrawlDrawer, setShowCrawlDrawer] = useState(false);
  const [crawlUrl, setCrawlUrl] = useState('');
  const [apiKey, setApiKey] = useState('dev-search-api-key-change-me');
  const [crawlStatus, setCrawlStatus] = useState('');
  const [crawlIsError, setCrawlIsError] = useState(false);
  const [crawling, setCrawling] = useState(false);

  const fetchHealth = async () => {
    try {
      const res = await fetch(`${API_BASE}/health`);
      if (res.ok) {
        setHealth(await res.json());
      }
    } catch {
      setHealth(null);
    }
  };

  useEffect(() => {
    fetchHealth();
  }, []);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) return;
    setLoading(true);
    setSearchError('');
    try {
      const res = await fetch(`${API_BASE}/api/v1/search`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query: trimmed,
          top_k: 10,
          semantic_weight: semanticWeight,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setSearchError(typeof data.detail === 'string' ? data.detail : 'Search request failed.');
        setResults([]);
      } else {
        setResults(data.results || []);
        setLatencyMs(data.latency_ms ?? null);
        setSearchedQuery(trimmed);
      }
    } catch (err) {
      setSearchError(`Unable to reach search API (${API_BASE}): ${String(err)}`);
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  const handleCrawl = async (e: React.FormEvent) => {
    e.preventDefault();
    const target = crawlUrl.trim();
    if (!target) return;
    setCrawling(true);
    setCrawlIsError(false);
    setCrawlStatus(`Fetching and indexing ${target}...`);
    try {
      const res = await fetch(`${API_BASE}/api/v1/crawl`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-API-Key': apiKey,
        },
        body: JSON.stringify({
          url: target,
          max_pages: 5,
          same_domain_only: true,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        const msg =
          typeof data.detail === 'string'
            ? data.detail
            : JSON.stringify(data.detail || 'Crawl failed');
        setCrawlIsError(true);
        setCrawlStatus(`Crawl error: ${msg}`);
      } else {
        setCrawlIsError(false);
        setCrawlStatus(
          `Indexed ${data.pages_indexed} page(s) from ${data.seed_url}`
        );
        setCrawlUrl('');
        fetchHealth();
      }
    } catch (err) {
      setCrawlIsError(true);
      setCrawlStatus(`Request failed (${API_BASE}): ${String(err)}`);
    } finally {
      setCrawling(false);
    }
  };

  const lexicalPercent = Math.round((1 - semanticWeight) * 100);
  const semanticPercent = Math.round(semanticWeight * 100);

  return (
    <div className="app-root">
      <header className="topbar">
        <div className="brand">Web Search &amp; Index</div>
        <div className="status-bar">
          <span className="status-pill">
            <span className={`dot ${health ? 'online' : ''}`} />
            {health ? `Index: ${health.canonical_documents} docs` : 'Backend offline'}
          </span>
          {health && <span>Vectors: {health.cpp_indexed_vectors}</span>}
          <button
            type="button"
            className="btn"
            onClick={() => setShowCrawlDrawer((prev) => !prev)}
          >
            {showCrawlDrawer ? 'Close Indexer' : 'Index URL'}
          </button>
        </div>
      </header>

      <main className="page-shell">
        <section className="search-panel">
          <form className="search-row" onSubmit={handleSearch}>
            <input
              type="search"
              className="search-input"
              placeholder="Search indexed pages by keyword or topic..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Search query"
            />
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? 'Searching...' : 'Search'}
            </button>
          </form>

          <div className="controls-row">
            <label className="weight-control">
              <span>
                Ranking: Lexical {lexicalPercent}% / Semantic {semanticPercent}%
              </span>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={semanticWeight}
                onChange={(e) => setSemanticWeight(parseFloat(e.target.value))}
              />
            </label>
            {latencyMs !== null && searchedQuery && (
              <span>{latencyMs.toFixed(2)} ms</span>
            )}
          </div>
        </section>

        {showCrawlDrawer && (
          <section className="crawl-drawer" aria-label="Crawl and index website">
            <h2>Crawl &amp; Index Website</h2>
            <form className="crawl-grid" onSubmit={handleCrawl}>
              <input
                type="url"
                className="field-input"
                placeholder="https://example.com"
                value={crawlUrl}
                onChange={(e) => setCrawlUrl(e.target.value)}
                required
              />
              <input
                type="password"
                className="field-input"
                placeholder="API Key"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                aria-label="API Key"
                required
              />
              <button type="submit" className="btn btn-primary" disabled={crawling}>
                {crawling ? 'Indexing...' : 'Index'}
              </button>
            </form>
            {crawlStatus && (
              <div className={`notice ${crawlIsError ? 'err' : 'ok'}`}>
                {crawlStatus}
              </div>
            )}
          </section>
        )}

        {searchError && <div className="notice err">{searchError}</div>}

        {searchedQuery && !searchError && (
          <div className="results-meta">
            <span>
              {results.length} {results.length === 1 ? 'result' : 'results'} for &ldquo;{searchedQuery}&rdquo;
            </span>
          </div>
        )}

        {results.length > 0 ? (
          <div className="result-list">
            {results.map((item) => (
              <article key={item.doc_id} className="result-item">
                <div className="result-url">
                  {item.domain} &middot; {item.url}
                </div>
                <h3 className="result-title">
                  <a href={item.url} target="_blank" rel="noopener noreferrer">
                    {item.title || item.url}
                  </a>
                </h3>
                <p className="result-snippet">{item.snippet}</p>
                <div className="result-footer">
                  <span>Score: {item.hybrid_score.toFixed(3)}</span>
                  <span>Semantic: {item.semantic_score.toFixed(3)}</span>
                  <span>Lexical: {item.lexical_score.toFixed(3)}</span>
                </div>
              </article>
            ))}
          </div>
        ) : (
          searchedQuery &&
          !loading &&
          !searchError && (
            <div className="empty-state">
              No matching documents found. Open <strong>Index URL</strong> to crawl pages first.
            </div>
          )
        )}
      </main>
    </div>
  );
}
