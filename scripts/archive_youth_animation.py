"""Publish the accessible download for the retired PAUSATF youth Flash player."""

import re

REPLAY = '<a href="javascript:replayFlash()">'
ARCHIVED_ANIMATION = (
    '<a href="https://github.com/pausatf/pausatf/blob/'
    '02fc51e8945056ba4d162f361d3d7326416e061d/content/Flash/YouthFlash3.swf">'
    'Original youth animation (archived Flash file)</a>'
)
# The old player emitted two adjacent links, sometimes wrapping its title or empty replay control.
CONTROL = re.compile(re.escape(REPLAY) + r'(?:<font [^<>]*></font>)?</a>'
                     r'<a href="/Flash/YouthFlash3\.swf"><(?:span|font) [^<>]*>'
                     r'Play flash video</(?:span|font)>\.?</a>(?:[ \t]+(?=\n))?')
OLD_SCRIPT_NOTE = "<!-- was InsertFlashMovie('youthFlashMovie') -->"
OLD_PLACEHOLDER = "<!-- flash replacement.  This section filled in with flash by javascript -->"


def retire_movie(pieces):
    """Replace the player in HTML markup, preserving scripts and unrelated comments."""
    if not any(CONTROL.search(markup) for markup in pieces[::2]):
        return
    for index in range(0, len(pieces), 2):
        markup = CONTROL.sub(ARCHIVED_ANIMATION, pieces[index])
        if index + 1 < len(pieces):
            note = pieces[index + 1]
            if note == OLD_SCRIPT_NOTE and markup.endswith(ARCHIVED_ANIMATION + " "):
                pieces[index + 1] = ""
                if pieces[index + 2].startswith("\n"):
                    markup = markup[:-1]
            elif note == OLD_PLACEHOLDER:
                # The note followed indentation in the exported file, on its own line.
                markup = markup.rstrip(" \t")
                pieces[index + 1] = ""
        pieces[index] = markup
