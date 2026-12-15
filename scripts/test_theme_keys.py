"""Exercise TheSource identifiers without loading WordPress or calling providers."""

import json
from pathlib import Path
import subprocess
import unittest


COMPONENTS = Path(__file__).resolve().parents[1] / "ansible/roles/wordpress/files/TheSource/core/components"


def probe(code):
    result = subprocess.run(["php", "-r", code], cwd=COMPONENTS, check=True, stdout=subprocess.PIPE)
    return json.loads(result.stdout)


class ThemeKeyTests(unittest.TestCase):
    def test_http_cache_varies_by_request_and_fits_transient_names(self):
        keys = probe("""
            require 'HTTPInterface.php';
            class CacheProbe extends ET_Core_HTTPInterface {
                public static function key($url, $body) {
                    return parent::_get_cache_key_for_request($url, $body);
                }
            }
            echo json_encode([
                CacheProbe::key('/items', ['page' => 1]),
                CacheProbe::key('/items', ['page' => 1]),
                CacheProbe::key('/items', ['page' => 2]),
                CacheProbe::key('/other', ['page' => 1]),
            ]);
        """)
        self.assertEqual(keys[0], keys[1])
        self.assertEqual(len(set(keys)), 3)
        self.assertRegex(keys[0], r"^et-core-http-response-[a-f0-9]{64}$")
        self.assertLessEqual(len(keys[0]), 172)

    def test_repeated_scripts_round_trip(self):
        original, restored, count = probe("""
            require 'data/ScriptReplacer.php';
            $scripts = new ET_Core_Data_ScriptReplacer();
            $html = '<script>a()</script><p>Text</p><script>b()</script><script>a()</script>';
            $clean = preg_replace_callback('|<script>.*?</script>|', [$scripts, 'replace'], $html);
            echo json_encode([$html, strtr($clean, $scripts->map()), count($scripts->map())]);
        """)
        self.assertEqual(original, restored)
        self.assertEqual(count, 2)

    def test_request_and_safe_mode_values_rotate_without_changing_format(self):
        values = probe("""
            define('ABSPATH', __DIR__);
            define('DAY_IN_SECONDS', 86400);
            define('SITECOOKIEPATH', '/');
            function is_ssl() { return true; }
            function et_core_is_safe_mode_active() { return true; }
            function update_option($key, $value) { $GLOBALS['options'][$key] = $value; }
            function wp_parse_args($args, $defaults) { return array_merge($defaults, $args); }
            require 'SupportCenter.php';
            require 'lib/OAuth.php';
            $center = (new ReflectionClass(ET_Core_SupportCenter::class))->newInstanceWithoutConstructor();
            $consumer = new ET_Core_LIB_OAuthConsumer('example', 'test');
            $values = [];
            for ($i = 0; $i < 2; $i++) {
                $center->set_safe_mode_cookie();
                $values[] = $options['et-support-center-safe-mode-verify'];
                $request = ET_Core_LIB_OAuthRequest::from_consumer_and_token($consumer, null, 'GET', '/');
                $values[] = $request->get_parameter('oauth_nonce');
            }
            echo json_encode($values);
        """)
        self.assertEqual(len(set(values)), 4)
        for value in values:
            self.assertRegex(value, r"^[a-f0-9]{32}$")
