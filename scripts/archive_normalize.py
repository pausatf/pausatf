"""Publish legacy HTML without reserializing historical race text or tables."""

from pathlib import Path
import re


HEAD = (Path(__file__).resolve().parents[1] / "archive-src/document-head.html").read_text(
    encoding="utf-8"
).removesuffix("\n")
DOCTYPE = "<!DOCTYPE html>\n"
TAGS = re.compile(
    r"""<[a-z][\w:.-]*(?:[^<>"']|"[^"]*"|'[^']*')*>""",
    re.IGNORECASE | re.DOTALL,
)
ATTRIBUTES = re.compile(r"""\s+[\w:.-]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?""")
STYLE = re.compile(r"""\s+style=(["'])(.*?)\1""", re.IGNORECASE | re.DOTALL)
OFFICE_PROPERTY = re.compile(r"(?:^|(?<=;))(\s*)mso-[\w-]+\s*:[^;]*(?:;|$)", re.IGNORECASE)
OFFICE_NAMESPACE = re.compile(
    r'\s+xmlns:[ovwx]="urn:schemas-microsoft-com:[^"]+"', re.IGNORECASE
)
OFFICE_CONDITIONAL = re.compile(
    r"<!--\[if[^\]]*\bmso\b[^\]]*\]>.*?<!\[endif\]-->", re.IGNORECASE | re.DOTALL
)
LEGACY_CHARSET = re.compile(
    r"[ \t]*<meta\b[^>]*\bcharset\s*=[^>]*>[ \t]*\n?", re.IGNORECASE
)
OFFICE_METADATA = re.compile(
    r"""<meta\b[^>]*\bname=["']?ProgId\b[^>]*>\n?|"""
    r"""<link\b[^>]*\brel=["']?File-List\b[^>]*>\s*""", re.IGNORECASE
)
GENERATED_HEAD = re.compile(r"(<head\b[^>]*>)\n" + re.escape(HEAD), re.IGNORECASE)
HEAD_TAG = re.compile(r"<head\b[^>]*>", re.IGNORECASE)
HTML_TAG = re.compile(r"<html\b[^>]*>", re.IGNORECASE)
RAW_BLOCK = re.compile(
    r"<!--.*?-->|<script\b[^>]*>.*?</script\s*>|<style\b[^>]*>.*?</style\s*>",
    re.IGNORECASE | re.DOTALL,
)
OFFICE_OR_RAW = re.compile(
    OFFICE_CONDITIONAL.pattern + "|" + RAW_BLOCK.pattern, re.IGNORECASE | re.DOTALL
)


def clean_style(match):
    quote, value = match.groups()
    # Keep spacing and wrapping of standard declarations. Word also emits
    # semicolons immediately before the last, Office-specific declaration.
    value = OFFICE_PROPERTY.sub(r"\1", value).strip().strip(";").strip()
    return f" style={quote}{value}{quote}" if value else ""


def clean_office_attribute(match):
    attribute = match[0]
    if OFFICE_NAMESPACE.fullmatch(attribute):
        return ""
    style = STYLE.fullmatch(attribute)
    return clean_style(style) if style else attribute


def clean_office_tag(match):
    return ATTRIBUTES.sub(clean_office_attribute, match[0])


def clean_markup(text, word):
    text = GENERATED_HEAD.sub(r"\1", text, count=1)
    text = LEGACY_CHARSET.sub("", text)
    if word:
        text = OFFICE_METADATA.sub("", text)
        text = re.sub(r"<o:p>(?:\s|&nbsp;)*</o:p>", "", text, flags=re.IGNORECASE)
        text = re.sub(r"</?o:p>", "", text, flags=re.IGNORECASE)
        text = TAGS.sub(clean_office_tag, text)
    return text


def publish_markup(text, word):
    # Store raw text segments separately so markup-like strings in scripts,
    # embedded CSS or comments do not become elements or metadata.
    pieces = re.split("(" + RAW_BLOCK.pattern + ")", text, flags=RAW_BLOCK.flags)
    head = html = None
    for index in range(0, len(pieces), 2):
        fragment = clean_markup(pieces[index], word)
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
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw_bytes.decode("cp1252")
        except UnicodeDecodeError as error:
            raise ValueError(f"Unknown archive text encoding in {relative_path}") from error

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\A\s*<!doctype\b[^>]*>\s*", "", text, count=1, flags=re.IGNORECASE)
    word = bool(re.search(
        r"<meta\b[^>]*(?:Microsoft\s+Word|Word\.Document)", text, re.IGNORECASE
    ))
    if word:
        text = OFFICE_OR_RAW.sub(
            lambda block: "" if OFFICE_CONDITIONAL.fullmatch(block[0]) else block[0], text
        )
    text = publish_markup(text, word)
    text = re.sub(r"http://(?:www\.)?pausatf\.org/", "/", text, flags=re.IGNORECASE)
    return DOCTYPE + text
