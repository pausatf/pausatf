import re
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ArchiveLayoutTableTests(unittest.TestCase):
    def test_informational_page_tables_are_presentational(self):
        pages = (
            "content/data/medicalsupervision.html",
            "content/data/refresh.html",
            "content/data/tf.html",
            "content/data/yphotos.html",
        )
        for filename in pages:
            with self.subTest(filename=filename):
                source = (ROOT / filename).read_text(encoding="utf-8")
                tables = re.findall(r"<table\b[^>]*>", source, re.I)
                self.assertEqual(len(tables), 2)
                self.assertTrue(
                    all(re.search(r"\brole=[\"']presentation[\"']", table, re.I) for table in tables),
                    tables,
                )


if __name__ == "__main__":
    unittest.main()
