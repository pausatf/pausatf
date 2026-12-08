"""Build related youth editions from a historical page and its named editorial region."""

import re


EDITION = re.compile(rb"<!-- archive:youth-edition ([A-Za-z][A-Za-z0-9_.-]*\.html)(?: (featured-player|social-badge))? -->")
REGION = re.compile(rb"<!-- archive:youth-region (featured-player|social-badge) -->\n")
END = b"<!-- /archive:youth-region -->\n"


def region_content(page, key=None, replacement=None):
    marker = REGION.search(page)
    if marker is None:
        if key or END in page:
            raise ValueError("Missing youth edition region")
        return page
    original, end, after = page[marker.end():].partition(END)
    if not end or REGION.search(original) or REGION.search(after) or END in after:
        raise ValueError("A youth edition must have one complete named region")
    if key and key != marker[1]:
        raise ValueError("The youth edition and its source name different regions")
    return page[:marker.start()] + (original if key is None else replacement) + after


def render_youth_edition(data, directory):
    heading, _, body = data.partition(b"\n")
    if not heading.startswith(b"<!-- archive:youth-edition "):
        return region_content(data)
    edition = EDITION.fullmatch(heading)
    if not edition or (not edition[2] and body.strip()):
        raise ValueError("Invalid youth edition declaration")
    source = directory / edition[1].decode("ascii")
    if source.is_symlink():
        raise ValueError("A youth edition must use its canonical source")
    page = source.read_bytes()
    if page.startswith(b"<!-- archive:youth-edition "):
        raise ValueError("A youth edition cannot select another edition")
    return region_content(page, edition[2], body)
