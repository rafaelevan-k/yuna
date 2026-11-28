"""Pencarian web via DuckDuckGo (ddgs). Tidak pernah melempar error."""
import logging

logger = logging.getLogger(__name__)


def web_search(query: str, max_results: int = 5) -> list[dict]:
    """[{"title": ..., "snippet": ..., "url": ...}], atau [] kalau gagal."""
    try:
        from ddgs import DDGS

        with DDGS(timeout=10) as ddgs:
            return [
                {"title": r.get("title"), "snippet": r.get("body"), "url": r.get("href")}
                for r in ddgs.text(query, max_results=max_results)
            ]
    except Exception as e:
        logger.warning("Pencarian web gagal: %s", e)
        return []
