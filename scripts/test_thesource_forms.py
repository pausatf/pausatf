"""Render TheSource forms with local substitutes for WordPress callbacks."""

from pathlib import Path
import re
import subprocess
import unittest


THEME = Path(__file__).resolve().parents[1] / "ansible/roles/wordpress/files/TheSource"
HELPERS = """
function esc_attr($text) { return htmlspecialchars($text); }
function esc_html($text) { return htmlspecialchars($text); }
function esc_url($url) { return htmlspecialchars($url); }
function esc_html__($text) { return esc_html($text); }
function esc_html_e($text) { echo esc_html($text); }
function esc_attr_e($text) { echo esc_attr($text); }
function wp_unique_id($prefix) { static $id = 0; return $prefix . ++$id; }
"""


def render(code):
    return subprocess.run(
        ["php", "-r", HELPERS + code], cwd=THEME, check=True, stdout=subprocess.PIPE, text=True
    ).stdout


class ThemeFormTests(unittest.TestCase):
    def test_search_label_encloses_the_query_field(self):
        form = render("""
            function home_url() { return '/'; }
            function get_search_query() { return 'Track & Field'; }
            require 'searchform.php';
        """)
        label = re.search(r'<label>(.*?)</label>', form, re.S).group(1)
        self.assertIn("Search this site", label)
        self.assertIn('name="s"', label)
        self.assertIn('value="Track &amp; Field"', label)
        self.assertNotIn('type="submit"', label)

    def test_portability_labels_target_only_their_own_dialog(self):
        markup = render("""
            define('ET_CORE_TEXTDOMAIN', 'test');
            function add_action() {}
            function add_query_arg() { return '/export'; }
            function admin_url() { return '/'; }
            function wp_create_nonce() { return 'test'; }
            function is_plugin_active() { return false; }
            require 'core/components/Portability.php';
            class Dialog extends ET_Core_Portability {
                public function __construct($type) {
                    $this->instance = (object) ['context' => $type, 'name' => 'Options', 'type' => $type];
                }
            }
            (new Dialog('post_type'))->modal();
            (new Dialog('post'))->modal();
        """)
        inputs = re.findall(r'<input id="([^"]+)" type="(text|file)"', markup)
        self.assertEqual([kind for _, kind in inputs], ["text", "file"] * 2)
        self.assertEqual(len({field for field, _ in inputs}), 4)
        for field, kind in inputs:
            title = "Export File Name" if kind == "text" else "Select File To Import"
            self.assertEqual(markup.count(f'<label for="{field}">{title}</label>'), 1)
