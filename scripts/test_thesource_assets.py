"""Exercise the ePanel stylesheet queue without a running WordPress install."""

import json
from pathlib import Path
import re
import subprocess
import unittest


THEME = Path(__file__).resolve().parents[1] / "ansible/roles/wordpress/files/TheSource"
PANEL = """
define( 'ABSPATH', __DIR__ );
function add_action() {}
function add_filter() {}
function get_current_screen() { return (object) array( 'id' => 'theme_options' ); }
function wp_style_is() { return false; }
function get_template_directory_uri() { return '/theme'; }
function et_get_theme_version() { return 'test'; }
function get_template_directory() { return __DIR__; }
function apply_filters( $name, $value ) {
    global $argv;
    return 'et_epanel_style_url' === $name && isset( $argv[1] ) ? $argv[1] : $value;
}
function wp_enqueue_style( $handle, $url, $dependencies ) {
    $GLOBALS['styles'][ $handle ] = array( $url, $dependencies );
}
require 'epanel/core_functions.php';
et_epanel_admin_scripts( 'theme_options' );
echo json_encode( $GLOBALS['styles'] );
"""


class ThemeAssetTests(unittest.TestCase):
    def styles(self, *args):
        result = subprocess.run(
            ["php", "-r", PANEL, "--", *args], cwd=THEME, check=True, capture_output=True
        )
        return json.loads(result.stdout)

    def test_panel_loads_local_styles_and_their_images(self):
        styles = self.styles()
        self.assertIn("epanel-style", styles)
        for url, _ in styles.values():
            sheet = THEME / url.removeprefix("/theme/")
            with self.subTest(sheet=sheet):
                css = sheet.read_text(encoding="utf-8")
                for relative in re.findall(r"""url\(['"]?(\.\./images/[^'")]+)""", css):
                    self.assertTrue((sheet.parent / relative).is_file(), relative)

    def test_custom_theme_styles_load_after_panel(self):
        override = "/custom/panel.css"
        self.assertEqual(self.styles(override)["epanel-theme-style"], [override, ["epanel-style"]])
