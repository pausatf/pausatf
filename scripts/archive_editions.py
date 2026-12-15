"""Publish related archive pages with their original editorial and navigation options."""

import re


# Existing youth editions keep their original source directives.
LEGACY_MARKER = re.compile(rb"(<!-- /?archive:)youth-(?=edition |region )")
EDITION = re.compile(rb"<!-- archive:edition ([A-Za-z][A-Za-z0-9_.-]*\.html)(?: (featured-player|social-badge))? -->")
START = b"<!-- archive:region "
END = b"<!-- /archive:region -->\n"
REGIONS = {
    b"featured-player", b"social-badge", b"menu-initialization", b"season-navigation",
    b"calendar-heading", b"novato-meet", b"eugene-contact", b"calendar-footer",
}


def regions(page):
    """Return the leading bytes and each named region with its following bytes."""
    lead, *blocks = page.split(START)
    if END in lead:
        raise ValueError("Unexpected archive edition region ending")
    named = {}
    for block in blocks:
        name, _, body = block.partition(b" -->\n")
        content, closed, following = body.partition(END)
        if name not in REGIONS or name in named or not closed or END in following:
            raise ValueError("An archive edition must have one complete named region per name")
        named[name] = (content, following)
    return lead, named


def region_content(page, overrides=None):
    lead, named = regions(page)
    overrides = overrides or {}
    if overrides.keys() - named.keys():
        raise ValueError("The archive edition and its source name different regions")
    parts = [lead]
    for name, (content, following) in named.items():
        parts.extend((overrides.get(name, content), following))
    return b"".join(parts)


def render_edition(data, directory):
    data = LEGACY_MARKER.sub(rb"\1", data)
    heading, _, body = data.partition(b"\n")
    if not heading.startswith(b"<!-- archive:edition "):
        return region_content(data)
    edition = EDITION.fullmatch(heading)
    if not edition:
        raise ValueError("Invalid archive edition declaration")
    if edition[2]:
        overrides = {edition[2]: body}
    else:
        lead, named = regions(body)
        if lead.strip() or any(following.strip() for _, following in named.values()):
            raise ValueError("Invalid archive edition declaration")
        overrides = {name: content for name, (content, _) in named.items()}

    source = directory / edition[1].decode("ascii")
    if source.is_symlink():
        raise ValueError("An archive edition must use its canonical source")
    page = LEGACY_MARKER.sub(rb"\1", source.read_bytes())
    if page.startswith(b"<!-- archive:edition "):
        raise ValueError("An archive edition cannot select another edition")
    return region_content(page, overrides)
