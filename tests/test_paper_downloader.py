import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import paper_downloader


class FakeResponse:
    def __init__(self, data: bytes, content_type: str = "application/pdf"):
        self.data = data
        self.headers = {"Content-Type": content_type}

    def __enter__(self): return self
    def __exit__(self, *_): return None
    def read(self): return self.data


class DownloaderTests(unittest.TestCase):
    def test_safe_name_removes_path_characters(self):
        self.assertEqual(paper_downloader.safe_name("A/B: C?"), "A_B_ C")

    def test_missing_open_access_url_is_recorded(self):
        with tempfile.TemporaryDirectory() as directory:
            row = paper_downloader.download_paper(
                {"paperId": "abc", "title": "Paper", "externalIds": {}}, Path(directory), 1
            )
        self.assertEqual(row["pdfStatus"], "not_available_via_api")

    @patch("paper_downloader.api_request")
    def test_pdf_is_validated_and_written(self, request):
        request.return_value = FakeResponse(b"%PDF-1.7\ncontent")
        paper = {"paperId": "1234567890abcdef", "title": "Useful Paper", "year": 2026,
                 "externalIds": {}, "openAccessPdf": {"url": "https://example.test/paper.pdf"}}
        with tempfile.TemporaryDirectory() as directory:
            row = paper_downloader.download_paper(paper, Path(directory), 1)
            self.assertTrue((Path(directory) / row["localFilename"]).exists())
        self.assertEqual(row["pdfStatus"], "downloaded")


if __name__ == "__main__":
    unittest.main()
