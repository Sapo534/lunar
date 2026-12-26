"""Check local references used by the static documentation and its navigation."""

from html.parser import HTMLParser
from pathlib import Path


SITE = Path(__file__).resolve().parents[1] / "site"


class SiteParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.routes: set[str] = set()
        self.command_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = dict(attrs)
        if name := data.get("id"):
            assert name not in self.ids
            self.ids.add(name)
        if tag in ("article", "h2"):
            assert data.get("id")
            self.routes.add(data["id"])
        if tag == "article":
            assert data.get("data-icon")
        if url := data.get("href") or data.get("src"):
            self.links.append(url)

    def handle_data(self, data: str) -> None:
        if data.startswith("curl "):
            assert data == "curl -fsSL https://sapo534.github.io/lunar/install.sh | bash"
            self.command_count += 1


def test_documentation_links() -> None:
    page = SiteParser()
    page.feed((SITE / "index.html").read_text())
    page.close()
    assert "start" in page.routes
    assert page.command_count >= 1
    assert "install.sh" in page.links
    for url in page.links:
        if url.startswith("#"):
            assert url[1:] in page.routes
        elif not url.startswith("https://"):
            assert not url.startswith("/") and (SITE / url).is_file()
