"""Check scoresheet transient keys with synthetic WordPress settings."""

import hashlib
import hmac
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
HANDLER = "wp-content/plugins/pausatf-membership/includes/class-score-handler.php"
PROBE = """
define('ABSPATH', __DIR__);
function wp_salt($scheme) {
    if ($scheme !== 'auth') {
        throw new LogicException('Unexpected salt scheme');
    }
    return $GLOBALS['argv'][2];
}
function sanitize_text_field($text) { return trim($text); }
function wp_verify_nonce($nonce, $action) { return true; }
function get_transient($key) { $GLOBALS['seen_key'] = $key; return 10; }
function is_wp_error($value) { return $value instanceof WP_Error; }
function __($message, $domain) { return $message; }
class WP_Error {
    public function __construct(public string $code, string $message) {}
}
if (isset($argv[3])) { $_SERVER['REMOTE_ADDR'] = $argv[3]; }
require $argv[1];
$result = PAUSATF_Score_Handler::handle_submission([]);
if (!is_wp_error($result) || $result->code !== 'rate_limited') {
    throw new LogicException('Expected the eleventh submission to be refused');
}
echo $GLOBALS['seen_key'];
"""


def key(salt, *address):
    return subprocess.run(
        ["php", "-r", PROBE, HANDLER, salt, *address],
        cwd=ROOT, capture_output=True, check=True, text=True, timeout=10,
    ).stdout


class ScoreRateKeyTests(unittest.TestCase):
    def test_key_uses_site_salt_and_address(self):
        address = "2001:db8::42"
        digest = hmac.new(b"first-site", address.encode(), hashlib.sha256).hexdigest()
        expected = "pausatf_score_rate_" + digest
        self.assertEqual(key("first-site", address), expected)
        self.assertNotEqual(key("second-site", address), expected)
        self.assertNotEqual(key("first-site", "192.0.2.1"), expected)

    def test_missing_address_uses_the_existing_fallback(self):
        self.assertEqual(key("first-site"), key("first-site", "0.0.0.0"))
