"""Keep retired PAUSATF destinations out of the published archive."""

import re
import tempfile
import unittest
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit


from build_archive import build_archive
RETIRED = {
    "/flash/youthflash2.swf",
    "/flash/youthflash3.swf",
    "/php/clubprofiles.php",
    "/data/php/clubprofiles.php",
    "/php/batchlist.php",
    "/php/enterss1.php",
}
FILENAMES = re.compile("|".join(re.escape(path.rsplit("/", 1)[1]) for path in sorted(RETIRED)), re.I)
URL_ATTRIBUTES = {"action", "src", "href", "data", "formaction"}


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        self.urls.extend(value for key, value in attrs if key in URL_ATTRIBUTES and value)
        parameters = dict(attrs)
        if tag == "param" and (parameters.get("name") or "").lower() == "movie":
            self.urls.append(parameters.get("value") or "")


class RetiredArchiveLinksTests(unittest.TestCase):
    def test_pages_use_current_or_archived_destinations(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        content = Path(fixture.name) / "site"
        build_archive(content)
        broken = []
        for page in content.rglob("*"):
            if page.suffix.lower() not in {".html", ".htm", ".php", ".js"} or not page.is_file():
                continue
            source = page.read_bytes().decode("utf-8", errors="replace")
            if not FILENAMES.search(source):
                continue
            links = PageLinks()
            links.feed(source)
            links.urls.extend(re.findall(r"""\bnew\s+FlashObject\(\s*["']([^"']+)""", source))
            public_path = page.relative_to(content).as_posix()
            base = "https://www.pausatf.org/" + public_path
            for url in links.urls:
                if not FILENAMES.search(url):
                    continue
                resource = urlsplit(urljoin(base, unescape(url)))
                if resource.hostname in {"pausatf.org", "www.pausatf.org"} and unquote(resource.path).lower() in RETIRED:
                    broken.append((public_path, url))
        self.assertEqual(broken, [])
