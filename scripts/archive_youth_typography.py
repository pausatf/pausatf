"""Publish the youth pages' original menu, news and membership text styles."""

from html.parser import HTMLParser
import re
from urllib.parse import urlsplit


FONT_CLASSES = {
    (("size", "-1"),): "archive-font-small",
    (("size", "2"),): "archive-font-small",
    (("color", "white"), ("size", "2")): "archive-font-small archive-font-white",
    (("color", "white"),): "archive-font-white",
    (("color", "black"),): "archive-font-black",
}
INLINE = frozenset("a b em font i span strong sub sup u".split())
BLOCK = frozenset("p div table td th tr li ul ol body h1 h2 h3 h4 h5 h6 section form hr".split())
POINTER_IMAGES = {"pointer.gif", "lilpointer.png"}
FONT_CLOSE = re.compile(r"</font\s*>", re.IGNORECASE)


def marks_news_or_membership(tag, attributes):
    if tag == "img":
        src = attributes.get("src") or ""
        return src.partition("?")[0].rsplit("/", 1)[-1].lower() in POINTER_IMAGES
    if tag == "a":
        try:
            url = urlsplit(attributes.get("href") or "")
            return url.hostname in {"www.usatf.org", "usatf.org"} and url.path.rstrip("/") == "/membership"
        except ValueError:
            return False
    return False


class YouthTypography(HTMLParser):
    """Locate balanced inline elements within the historical editorial sections."""

    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.lines = [0, *(match.end() for match in re.finditer("\n", source))]
        self.inline = []
        self.lists = []
        self.paragraph = None
        self.editorial = False
        self.regions = []
        self.fonts = []

    def position(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def close_paragraph(self, end):
        if self.paragraph is not None and self.editorial:
            self.regions.append((self.paragraph, end))
        self.paragraph = None
        self.editorial = False

    def handle_starttag(self, tag, attrs):
        start = self.position()
        attributes = dict(attrs)
        if tag in BLOCK:
            self.close_paragraph(start)
        if tag == "p":
            self.paragraph = start
        elif tag == "ul":
            menu = "menu" in (attributes.get("class") or "").split()
            self.lists.append((start, menu))
        if self.paragraph is not None and marks_news_or_membership(tag, attributes):
            self.editorial = True
        if tag in {"br", "img"}:
            return
        if tag not in INLINE:
            self.inline.clear()
            return
        css_class = None
        if tag == "font":
            key = tuple(sorted((name, (value or "").lower()) for name, value in attrs))
            css_class = FONT_CLASSES.get(key)
        self.inline.append((tag, start, start + len(self.get_starttag_text()), css_class))

    handle_startendtag = handle_starttag

    def handle_endtag(self, tag):
        end = self.position()
        if tag in BLOCK:
            self.close_paragraph(end)
        if tag == "ul" and self.lists:
            start, menu = self.lists.pop()
            if menu:
                self.regions.append((start, end))
        if tag in {"br", "img"} or not self.inline:
            return
        if self.inline[-1][0] != tag:
            self.inline.clear()
            return
        _, start, after_open, css_class = self.inline.pop()
        if css_class and (closing := FONT_CLOSE.match(self.source, end)):
            self.fonts.append((start, after_open, end, closing.end(), css_class))

    def render(self):
        self.feed(self.source)
        self.close()
        regions = iter(sorted(self.regions))
        region = next(regions, None)
        edits = []
        for start, after_open, end, after_close, css_class in sorted(self.fonts):
            while region and region[1] <= start:
                region = next(regions, None)
            if region and region[0] <= start and after_close <= region[1]:
                edits.append((start, after_open, f'<span class="{css_class}">'))
                edits.append((end, after_close, "</span>"))
        parts = []
        previous = 0
        for start, end, markup in sorted(edits):
            parts.extend((self.source[previous:start], markup))
            previous = end
        parts.append(self.source[previous:])
        return "".join(parts)
