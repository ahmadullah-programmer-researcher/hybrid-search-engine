import asyncio
import hashlib
import ipaddress
import socket
from collections import deque
from dataclasses import dataclass
from typing import List, Set
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from app.config import settings


@dataclass
class CrawledPage:
    url: str
    domain: str
    title: str
    content_text: str
    content_digest: str
    links: List[str]


def is_safe_public_url(raw_url: str) -> bool:
    """
    SSRF protection: blocks loopback, private RFC1918, link-local, metadata IPs,
    and non-HTTP(S) schemes.
    """
    parsed = urlparse(raw_url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0", "metadata.google.internal"):
        return False
    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
            ):
                return False
    except Exception:
        return False
    return True


def compute_crypto_agile_digest(text: str) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"sha256:v1:{digest}"


class WebCrawler:
    def __init__(self):
        self._robots_cache: dict[str, RobotFileParser] = {}

    async def _can_fetch(self, client: httpx.AsyncClient, url: str) -> bool:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots_cache:
            rp = RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            try:
                resp = await client.get(robots_url, timeout=5.0)
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                else:
                    rp.allow_all = True
            except Exception:
                rp.allow_all = True
            self._robots_cache[origin] = rp
        return self._robots_cache[origin].can_fetch(settings.crawl_user_agent, url)

    def _extract_page(self, url: str, html: str) -> CrawledPage:
        soup = BeautifulSoup(html, "lxml")
        for tag in soup(["script", "style", "noscript", "nav", "footer", "header"]):
            tag.decompose()

        title = (soup.title.string or "").strip() if soup.title and soup.title.string else url
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all(["h1", "h2", "h3", "p", "li", "article"])]
        body_text = " ".join(chunk for chunk in paragraphs if chunk)
        if not body_text:
            body_text = soup.get_text(" ", strip=True)
        body_text = " ".join(body_text.split())[:50000]

        base_parsed = urlparse(url)
        links: List[str] = []
        for anchor in soup.find_all("a", href=True):
            joined, _ = urldefrag(urljoin(url, anchor["href"]))
            p = urlparse(joined)
            if p.scheme in ("http", "https") and p.netloc == base_parsed.netloc:
                links.append(joined)

        return CrawledPage(
            url=url,
            domain=base_parsed.netloc.lower(),
            title=title[:500],
            content_text=body_text,
            content_digest=compute_crypto_agile_digest(body_text),
            links=list(dict.fromkeys(links)),
        )

    async def crawl(self, seed_url: str, max_pages: int = 5, same_domain_only: bool = True) -> List[CrawledPage]:
        if not is_safe_public_url(seed_url):
            raise ValueError("URL blocked by SSRF security policy or invalid scheme.")

        limit = max(1, min(max_pages, settings.max_crawl_pages_per_job))
        seed_domain = urlparse(seed_url).netloc.lower()
        visited: Set[str] = set()
        queue: deque[str] = deque([seed_url])
        results: List[CrawledPage] = []

        headers = {"User-Agent": settings.crawl_user_agent, "Accept": "text/html,application/xhtml+xml"}
        async with httpx.AsyncClient(headers=headers, follow_redirects=True, timeout=12.0) as client:
            while queue and len(results) < limit:
                current_url = queue.popleft()
                if current_url in visited:
                    continue
                visited.add(current_url)

                if not is_safe_public_url(current_url):
                    continue
                if not await self._can_fetch(client, current_url):
                    continue

                try:
                    resp = await client.get(current_url)
                    ctype = resp.headers.get("content-type", "")
                    if resp.status_code != 200 or "text/html" not in ctype:
                        continue
                    page = self._extract_page(str(resp.url), resp.text)
                    if len(page.content_text) >= 40:
                        results.append(page)
                    for nxt in page.links:
                        if nxt not in visited:
                            if not same_domain_only or urlparse(nxt).netloc.lower() == seed_domain:
                                queue.append(nxt)
                except Exception:
                    continue

                if queue and len(results) < limit:
                    await asyncio.sleep(settings.crawl_rate_limit_seconds)

        return results
