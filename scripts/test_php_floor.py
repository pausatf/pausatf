"""Every PHP version this repository states must be the same floor.

The floor is the PHP that the current Ubuntu LTS ships. Vendored themes and the
archived content/ tree are not covered.
"""

import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FLOOR = "8.5"
COMPACT = FLOOR.replace(".", "")
VENDORED = ("ansible/roles/wordpress/files/",)


def tracked(*pathspecs):
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--", *pathspecs],
        cwd=ROOT, check=True, capture_output=True, text=True,
    ).stdout
    return [
        name for name in listing.split("\0")
        if name and not name.startswith(VENDORED) and (ROOT / name).is_file()
    ]


def statements(pattern, *pathspecs):
    """Return (file:line, version) for every match of pattern's first group."""
    found = []
    for name in tracked(*pathspecs):
        text = (ROOT / name).read_text(encoding="utf-8", errors="replace")
        for number, line in enumerate(text.splitlines(), 1):
            found += [(f"{name}:{number}", value) for value in re.findall(pattern, line)]
    return found


class PhpFloorTests(unittest.TestCase):
    def assert_floor(self, found, expected=FLOOR):
        # An empty result means the check stopped matching, not that it passed.
        self.assertTrue(found, "no version statement found")
        self.assertEqual([item for item in found if item[1] != expected], [])

    def test_workflow_php_versions(self):
        self.assert_floor(statements(r"""php-version:\s*['"]?([0-9.]+)""", ".github/workflows"))

    def test_ansible_php_version_variables(self):
        self.assert_floor(statements(r"""^\s*php_version:\s*['"]?([0-9.]+)""", "ansible/*.yml"))

    def test_ansible_template_and_task_defaults(self):
        self.assert_floor(statements(r"""php_version \| default\(['"]([0-9.]+)""", "ansible"))

    def test_versioned_package_service_and_path_names(self):
        pathspecs = ("ansible/*.yml", "ansible/*.j2", "scripts/docker", "terraform/modules/droplet/*.yml")
        self.assert_floor(statements(r"(?<![a-z])php(?:-fpm)?/?([0-9]\.[0-9])", *pathspecs))
        self.assert_floor(statements(r"lsphp([0-9]{2})", *pathspecs), COMPACT)

    def test_cloud_init_statements(self):
        self.assert_floor(statements(r"PHP(?:_VERSION=| Version: |: | )([0-9]\.[0-9])",
                                     "terraform/modules/droplet/*.yml"))

    def test_container_images(self):
        self.assert_floor(statements(r"^FROM \S*php:?([0-9]\.[0-9])", "scripts/docker"))

    def test_requires_php_headers(self):
        self.assert_floor(statements(r"Requires PHP:\s*([0-9.]+)", "wordpress", "wp-content"))

    def test_composer_requirements(self):
        names = tracked("*composer.json")
        found = [(name, json.loads((ROOT / name).read_text())["require"]["php"]) for name in names]
        self.assert_floor(found, f">={FLOOR}")

    def test_phpcs_compatibility_target(self):
        self.assert_floor(statements(r'name="testVersion" value="([^"]+)"', "phpcs.xml.dist"), f"{FLOOR}-")


if __name__ == "__main__":
    unittest.main()
