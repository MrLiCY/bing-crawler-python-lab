from bs4 import BeautifulSoup

from bing_crawler_lab.bing_diagnostics import clean_text, diagnose_bing_page
from bing_crawler_lab.schemas import SearchError, SearchResult


def parse_bing_results(html: str, count: int = 10) -> list[SearchResult]:
    diagnosis = diagnose_bing_page(html)
    if diagnosis.page_type != "normal_results":
        raise SearchError(
            message="Bing did not return a normal result page.",
            reason=diagnosis.reason,
            error_type=diagnosis.page_type,
        )

    soup = BeautifulSoup(html, "html.parser")
    results: list[SearchResult] = []

    for item in soup.select("li.b_algo"):
        title_node = item.select_one("h2 a")
        if title_node is None:
            continue

        title = clean_text(title_node.get_text())
        url = title_node.get("href")

        if not title or not url:
            continue

        snippet_node = item.select_one(".b_caption p")
        if snippet_node is None:
            snippet_node = item.select_one("p")

        content = clean_text(snippet_node.get_text() if snippet_node else "")
        results.append(
            SearchResult(
                url=str(url),
                title=title,
                content=content,
                publishedDate=None,
            )
        )

        if len(results) >= count:
            break

    return results
