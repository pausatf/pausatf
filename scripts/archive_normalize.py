"""Publish legacy HTML without reserializing historical race text or tables."""

from archive_youth_animation import REPLAY, retire_movie
from pathlib import Path
import re


HEAD = (Path(__file__).resolve().parents[1] / "archive-src/document-head.html").read_text(
    encoding="utf-8"
).removesuffix("\n")
DOCTYPE = "<!DOCTYPE html>\n"
TAG_PUNCTUATION = re.compile(r"""[<>"']""")
ATTRIBUTE_NAME = re.compile(r"[\w:.-]+")
SPACES = re.compile(r"\s+")
UNQUOTED = re.compile(r"[^\s>]+")
OFFICE_PROPERTY_NAME = re.compile(r"mso-[\w-]+", re.IGNORECASE)
OFFICE_NAMESPACE = re.compile(
    r'\s+xmlns:[ovwx]="urn:schemas-microsoft-com:[^"]+"', re.IGNORECASE
)
META_TAG = re.compile(r"<meta\b[^<>]*>", re.IGNORECASE)
OFFICE_PRODUCER = re.compile(
    r"Microsoft\s+(?:Word|Excel)|Word\.Document|Excel\.Sheet|FrontPage\.Editor\.Document|MSHTML\s+\d",
    re.IGNORECASE,
)
CHARSET_ATTRIBUTE = re.compile(r"\bcharset\s*=", re.IGNORECASE)
SITE_URL = re.compile(r"\b(https?)://(?:www\.)?pausatf\.org/", re.IGNORECASE)
OFFICE_METADATA = re.compile(
    r"""<meta\b[^>]*\bname=["']?ProgId\b[^>]*>\n?|"""
    r"""<link\b[^>]*\brel=["']?File-List\b[^>]*>\s*""", re.IGNORECASE
)
GENERATED_HEAD = re.compile(r"(<head\b[^>]*>)\n" + re.escape(HEAD), re.IGNORECASE)
HEAD_TAG = re.compile(r"<head\b[^>]*>", re.IGNORECASE)
HTML_TAG = re.compile(r"<html\b[^>]*>", re.IGNORECASE)
RAW_OPEN = re.compile(r"<!--|<(script|style)\b", re.IGNORECASE)
RAW_CLOSE = {
    "script": re.compile(r"</script\s*>", re.IGNORECASE),
    "style": re.compile(r"</style\s*>", re.IGNORECASE),
    "comment": re.compile("-->"),
    "office": re.compile(r"<!\[endif\]-->", re.IGNORECASE),
}
COMMENT_CONDITION = re.compile(r"\[if([^][<>]*)\]>", re.IGNORECASE)
OFFICE_WORD = re.compile(r"\bmso\b", re.IGNORECASE)


def section_kind(text, opener, office_export):
    if opener[1]:
        return opener[1].lower()
    condition = COMMENT_CONDITION.match(text, opener.end()) if office_export else None
    return "office" if condition and OFFICE_WORD.search(condition[1]) else "comment"


def raw_sections(text, office_export):
    """Separate markup from unparsed script, style and comment contents."""
    pieces = []
    markup = []
    position = 0
    while (opener := RAW_OPEN.search(text, position)):
        kind = section_kind(text, opener, office_export)
        closing = RAW_CLOSE[kind].search(text, opener.end())
        end = closing.end() if closing else len(text)
        markup.append(text[position:opener.start()])
        # Keep markup on either side of an Office-only comment together.
        if kind != "office":
            pieces.extend(("".join(markup), text[opener.start():end]))
            markup.clear()
        position = end
    markup.append(text[position:])
    pieces.append("".join(markup))
    return pieces


# These two transcriptions retain the original publisher's inline CSS. Limit
# fallback additions to documents whose reviewed typography uses these families.
LEGACY_INLINE_STYLES = {"data/2005/officialrecertification.html", "data/XCREBEL2011.html"}
FONT_FALLBACKS = {
    "arial narrow": "sans-serif", "times": "serif", "times new roman": "serif",
    "wingdings": "fantasy", "amazone bt": "cursive", "lucida handwriting": "cursive",
}


def reviewed_declaration(field):
    name, colon, value = field.partition(":")
    name = name.strip().lower()
    if not colon:
        return field
    if name == "text-align" and value.strip().lower() == "general":
        return None
    if name == "font-family":
        family = value.strip().strip("'\"").lower()
        if family in FONT_FALLBACKS:
            body = field.rstrip()
            return body + ", " + FONT_FALLBACKS[family] + field[len(body):]
    return field


def css_fields(value):
    """Keep quoted strings and function arguments together when splitting declarations."""
    fields = []
    start = 0
    quote = ""
    depth = 0
    for index, char in enumerate(value):
        if quote:
            if char == quote:
                quote = ""
        elif char in ("'", '"'):
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        elif char == ";" and not depth:
            fields.append(value[start:index])
            start = index + 1
    fields.append(value[start:])
    return fields


def clean_style(value, office_export, repair_styles):
    # Removing a Word declaration retains its leading line breaks and the
    # semicolon belonging to the preceding standard declaration.
    # Leave complex escapes and CSS comments as written in these transcriptions.
    repair_styles = repair_styles and "\\" not in value and "/*" not in value
    fields = css_fields(value) if repair_styles else value.split(";")
    result = []
    for index, field in enumerate(fields):
        name, colon, _ = field.partition(":")
        published = reviewed_declaration(field) if repair_styles else field
        if published is None or (office_export and colon and OFFICE_PROPERTY_NAME.fullmatch(name.strip())):
            result.append(field[:len(field) - len(field.lstrip())])
        else:
            result.append(published)
            if index + 1 < len(fields):
                result.append(";")
    value = "".join(result)
    if office_export:
        value = value.strip().strip(";").strip()
    return value


def skip_space(tag, offset):
    space = SPACES.match(tag, offset)
    return space.end() if space else offset


def attribute_end(tag, offset):
    equal = skip_space(tag, offset)
    if not tag.startswith("=", equal):
        return offset
    start = skip_space(tag, equal + 1)
    if tag[start:start + 1] in ('"', "'"):
        return tag.index(tag[start], start + 1) + 1
    value = UNQUOTED.match(tag, start)
    return value.end() if value else start


# The meet notices used paired font tags for cancellations, links, and result years.
SCHEDULE_FONT_NAME = re.compile(r"</?font(?=[\s/>])", re.IGNORECASE)
SCHEDULE_FONT = re.compile(r"""<font\s+(color|size)\s*=\s*(['"])([\w-]+)\2\s*>""", re.IGNORECASE)
SCHEDULE_FONT_END = re.compile(r"</font\s*>", re.IGNORECASE)
SCHEDULE_STYLES = {
    ("color", "red"): "color: red",
    ("color", "black"): "color: black",
    ("size", "2"): "font-size: small",
    ("size", "4"): "font-size: large",
}


def schedule_font(tag):
    if SCHEDULE_FONT_END.fullmatch(tag):
        return "</span>"
    font = SCHEDULE_FONT.fullmatch(tag)
    if font:
        style = SCHEDULE_STYLES.get((font[1].lower(), font[3].lower()))
        if style is not None:
            return f'<span style="{style}">'
    raise ValueError(f"Unrecognized meet schedule font: {tag}")


def clean_tag(tag, office_export, repair_styles, schedule_fonts=False):
    if schedule_fonts and SCHEDULE_FONT_NAME.match(tag):
        return schedule_font(tag)
    pieces = []
    previous = 0
    offset = 1
    while (space := SPACES.search(tag, offset)):
        name = ATTRIBUTE_NAME.match(tag, space.end())
        if not name:
            offset = space.end()
            continue
        offset = attribute_end(tag, name.end())
        attribute = tag[space.start():offset]
        if office_export and OFFICE_NAMESPACE.fullmatch(attribute):
            replacement = ""
        elif tag[name.start():name.end() + 2].lower() in ('style="', "style='"):
            quote = tag[name.end() + 1]
            value = clean_style(tag[name.end() + 2:offset - 1], office_export, repair_styles)
            prefix = f" style={quote}" if office_export else tag[space.start():name.end() + 2]
            replacement = prefix + value + quote if value or not office_export else ""
        else:
            continue
        pieces.extend((tag[previous:space.start()], replacement))
        previous = offset
    pieces.append(tag[previous:])
    return "".join(pieces)


def is_attribute_quote(text, offset):
    while offset and text[offset - 1].isspace():
        offset -= 1
    return offset > 0 and text[offset - 1] == "="


def clean_tags(text, office_export, repair_styles, schedule_fonts=False):
    # Visit delimiters once, including those embedded in quoted attribute
    # values. A broken start tag cannot cause retries at earlier positions.
    pieces = []
    previous = 0
    start = None
    quote = None
    for marker in TAG_PUNCTUATION.finditer(text):
        symbol = marker[0]
        if quote and symbol != quote:
            continue
        if quote:
            quote = None
        elif symbol == "<":
            initial = text[marker.end():marker.end() + 1]
            is_tag = initial.isascii() and initial.isalpha()
            is_font_end = schedule_fonts and initial == "/" and SCHEDULE_FONT_END.match(text, marker.start())
            start = marker.start() if is_tag or is_font_end else None
        elif start is not None:
            if symbol == ">":
                pieces.extend((text[previous:start], clean_tag(text[start:marker.end()], office_export, repair_styles, schedule_fonts)))
                previous = marker.end()
                start = None
            elif is_attribute_quote(text, marker.start()):
                quote = symbol
            else:
                # A naked quote is a malformed tag, so start fresh at the next '<'.
                start = None
    pieces.append(text[previous:])
    return "".join(pieces)


def remove_legacy_charset(text):
    pieces = []
    previous = 0
    for tag in META_TAG.finditer(text):
        if not CHARSET_ATTRIBUTE.search(tag[0]):
            continue
        pieces.append(text[previous:tag.start()].rstrip(" \t"))
        previous = tag.end()
        while previous < len(text) and text[previous] in " \t":
            previous += 1
        if text.startswith("\n", previous):
            previous += 1
    pieces.append(text[previous:])
    return "".join(pieces)


def clean_markup(text, office_export, repair_styles, schedule_fonts=False):
    text = GENERATED_HEAD.sub(r"\1", text, count=1)
    text = remove_legacy_charset(text)
    if office_export:
        text = OFFICE_METADATA.sub("", text)
        text = re.sub(r"<o:p>(?:\s|&nbsp;)*</o:p>", "", text, flags=re.IGNORECASE)
        text = re.sub(r"</?o:p>", "", text, flags=re.IGNORECASE)
    if office_export or repair_styles or schedule_fonts:
        text = clean_tags(text, office_export, repair_styles, schedule_fonts)
    return text


def publish_markup(text, office_export, repair_styles, schedule_fonts=False):
    # Store raw text segments separately so markup-like strings in scripts,
    # embedded CSS or comments do not become elements or metadata.
    pieces = raw_sections(text, office_export)
    if REPLAY in text:
        retire_movie(pieces)
    head = html = None
    for index in range(0, len(pieces), 2):
        fragment = clean_markup(pieces[index], office_export, repair_styles, schedule_fonts)
        pieces[index] = fragment
        if head is None and (match := HEAD_TAG.search(fragment)):
            head = (index, match.end())
        if html is None and (match := HTML_TAG.search(fragment)):
            html = (index, match.end())
    new_head = "<head>\n" + HEAD + "\n</head>"
    if head is None and html is None:
        return new_head + "\n" + "".join(pieces)
    index, offset = head or html
    fragment = pieces[index]
    insert = HEAD if head else new_head
    pieces[index] = fragment[:offset] + "\n" + insert + fragment[offset:]
    return "".join(pieces)


def normalize_page(relative_path, raw_bytes):
    """Return the reviewed publication format for a listed archival source."""
    # This export has a binary prefix before its complete HTML document.
    if relative_path == "data/1997/XCNat97.html" and raw_bytes.startswith(bytes.fromhex("d0cf11e0a1b11ae1")):
        raw_bytes = raw_bytes[raw_bytes.index(b'<HTML lang="en">'):]
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw_bytes.decode("cp1252")
        except UnicodeDecodeError as error:
            raise ValueError(f"Unknown archive text encoding in {relative_path}") from error

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\A\s*<!doctype\b[^>]*>\s*", "", text, count=1, flags=re.IGNORECASE)
    office_export = any(OFFICE_PRODUCER.search(tag[0]) for tag in META_TAG.finditer(text))
    text = publish_markup(text, office_export, relative_path in LEGACY_INLINE_STYLES,
                          schedule_fonts=relative_path == "data/2007/ytfschedule2007.html")
    text = SITE_URL.sub(lambda url: "/" if url[1].lower() == "http" else url[0], text)
    return DOCTYPE + text
