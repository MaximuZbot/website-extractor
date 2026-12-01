"""Unit tests for Website Content Extractor core config, utils, and history DB."""

import os
import tempfile
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

from engine import utils
from models import history_db
from models.job_config import JobConfig


class TestJobConfig(unittest.TestCase):
    def test_valid_config_and_nlp_overrides(self):
        cfg = JobConfig(
            website="https://example.com",
            output_directory="./out",
            extra_requirements="depth 5, max pages 12, download pdf, ignore blog, prioritize products, svg",
            max_pages=50,
            max_depth=3,
        )
        cfg.validate()
        self.assertEqual(cfg.max_depth, 5)
        self.assertEqual(cfg.max_pages, 12)
        self.assertTrue(cfg.download_pdfs)
        self.assertTrue(cfg.ignore_blogs)
        self.assertTrue(cfg.prioritize_products)
        self.assertTrue(cfg.download_svg_icons)

    def test_invalid_url_raises_value_error(self):
        cfg = JobConfig(website="ftp://example.com", output_directory="./out")
        with self.assertRaises(ValueError):
            cfg.validate()

    def test_missing_output_dir_raises_value_error(self):
        cfg = JobConfig(website="https://example.com", output_directory="")
        with self.assertRaises(ValueError):
            cfg.validate()


class TestEngineUtils(unittest.TestCase):
    def test_url_normalization_and_internal_matching(self):
        self.assertEqual(utils.clean_url("https://example.com/docs/#intro"), "https://example.com/docs")
        self.assertTrue(utils.is_internal_url("https://sub.example.com/page", "https://www.example.com"))
        self.assertFalse(utils.is_internal_url("https://other.org/page", "https://example.com"))
        self.assertEqual(utils.get_url_path_slug("https://example.com/"), "index")
        self.assertEqual(utils.clean_filename('a/b:c*?"<>|'), "a_b_c")

    def test_css_selector_with_id_and_siblings(self):
        html = '<div id="main"><section><p>One</p><p>Two</p></section></div>'
        soup = BeautifulSoup(html, "html.parser")
        second_p = soup.find_all("p")[1]
        selector = utils.get_css_selector(second_p)
        self.assertIn("div#main", selector)
        self.assertIn("p:nth-of-type(2)", selector)


class TestHistoryDB(unittest.TestCase):
    def test_crud_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp_db = os.path.join(tmp, "history.db")
            with patch.object(history_db, "HISTORY_DB", temp_db):
                history_db.add_entry(
                    website="https://example.com",
                    output_directory=tmp,
                    date_completed="2026-12-01",
                    pages_crawled=10,
                    products_found=3,
                    images_downloaded=24,
                    zip_path=os.path.join(tmp, "project.zip"),
                )
                entries = history_db.get_all_entries()
                self.assertEqual(len(entries), 1)
                self.assertEqual(entries[0]["website"], "https://example.com")
                self.assertEqual(entries[0]["pages_crawled"], 10)

                history_db.delete_entry(entries[0]["id"])
                self.assertEqual(history_db.get_all_entries(), [])


if __name__ == "__main__":
    unittest.main()
