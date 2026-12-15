"""Render the two historical control-spacing variants of the youth newsletter form."""

import re


MARKER = re.compile(rb"<!-- archive:youth-newsletter (spaced|compact)( email-list)? -->")


def render_newsletter(data, sources):
    template = (sources / "youth-newsletter.html").read_bytes().removesuffix(b"\n")

    def form(match):
        line_start = data.rfind(b"\n", 0, match.start()) + 1
        preceding = data[line_start:match.start()]
        indent = preceding if not preceding.strip(b" \t") else b""
        layout = match[1]
        child_line = b"\n" + indent + b"\t"
        field_gap, button_gap = b" ", b"&nbsp;"
        if layout == b"spaced":
            field_gap += child_line
            button_gap = child_line + button_gap + child_line
        title = b"Join Our PA/USATF Youth Email List" if match[2] else b"Join our PA/USATF Youth Newsletter"
        content = template.replace(b"{{title}}", title)
        content = content.replace(b"\n", b"\n" + indent)
        return content.replace(b"{{field-gap}}", field_gap).replace(b"{{button-gap}}", button_gap)

    output = MARKER.sub(form, data)
    if b"<!-- archive:youth-newsletter" in output:
        raise ValueError("Unknown youth newsletter form layout")
    return output
