from ddgs import DDGS


def web_search(query: str, max_results: int = 5) -> list:
    """
    Return list of search results:
    [{"title": "...", "snippet": "...", "url": "..."}]
    Tidak pernah melempar error: kalau pencarian gagal, kembalikan [].
    """
    try:
        with DDGS(timeout=10) as ddgs:
            return [
                {"title": r.get("title"), "snippet": r.get("body"), "url": r.get("href")}
                for r in ddgs.text(query, max_results=max_results)
            ]
    except Exception as e:
        print(f"[WEB] pencarian gagal: {e}")
        return []
