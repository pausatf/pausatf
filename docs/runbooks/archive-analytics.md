# Archive privacy checks

The archive serves historical pages without visitor analytics. Keep tracking
scripts, campaign redirects and tracking pixels out of restored pages and shared
templates. Preserve race results, navigation and unrelated interactive features.

Run `python3 -m unittest discover -s scripts -p 'test_archive_https.py'` from
a complete checkout. The test builds the static site and scans the shipped
files, including HTML aliases, for known tracking code and endpoints.

This check covers repository output. After an approved release, check browser
network traffic with JavaScript enabled and disabled. Verify that the live
CDN, WordPress plugins and cached pages do not add tracking.
