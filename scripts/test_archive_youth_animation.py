"""The historical Flash controls publish a single archival download."""

import unittest

from archive_normalize import normalize_page
from archive_youth_animation import ARCHIVED_ANIMATION, OLD_SCRIPT_NOTE, REPLAY


class YouthAnimationTests(unittest.TestCase):
    def test_retire_real_control_and_leave_script_examples_alone(self):
        control = (REPLAY + '</a><a href="/Flash/YouthFlash3.swf">'
                   '<font size="1" color="white">Play flash video</font>.</a>')
        script = '<script type="text/plain">' + control + '</script>'
        page = '<html><body>' + script + control + ' ' + OLD_SCRIPT_NOTE + '\n</body></html>'
        rendered = normalize_page("indexyouth.html", page.encode())
        self.assertIn(script, rendered)
        self.assertIn(ARCHIVED_ANIMATION + "\n</body>", rendered)
        self.assertNotIn(OLD_SCRIPT_NOTE, rendered)
