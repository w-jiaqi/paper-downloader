#!/usr/bin/env python3
"""Download open-access papers exposed by the Semantic Scholar API."""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import json
import os
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

API_ROOT = "https://api.semanticscholar.org/graph/v1"
FIELDS = "paperId,title,year,venue,externalIds,url,openAccessPdf,publicationDate"


def api_request(url: str, api_key: str | None, timeout: float, attempts: int = 3):
    headers = {"User-Agent": "paper-downloader/1.0"}
    if api_key:
        headers["x-api-key"] = api_key
    for attempt in range(attempts):
        try:
            return urllib.request.urlopen(
                urllib.request.Request(url, headers=headers), timeout=timeout
            )
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
            if attempt == attempts - 1:
                raise
            time.sleep(2**attempt)


def fetch_author(author_id: str, api_key: str | None, timeout: float) -> dict[str, Any]:
    fields = urllib.parse.urlencode({"fields": "name,url,paperCount"})
    with api_request(f"{API_ROOT}/author/{author_id}?{fields}", api_key, timeout) as response:
        return json.load(response)


def fetch_papers(author_id: str, api_key: str | None, timeout: float) -> list[dict[str, Any]]:
    papers: list[dict[str, Any]] = []
    offset = 0
    while True:
        query = urllib.parse.urlencode({"limit": 100, "offset": offset, "fields": FIELDS})
        with api_request(
            f"{API_ROOT}/author/{author_id}/papers?{query}", api_key, timeout
        ) as response:
            page = json.load(response)
        papers.extend(page.get("data", []))
        if "next" not in page:
            return papers
        offset = page["next"]
        time.sleep(1)


def safe_name(value: str, limit: int = 170) -> str:
    value = re.sub(r"[^\w .()\[\]-]+", "_", value, flags=re.UNICODE)
    value = re.sub(r"\s+", " ", value).strip(" ._")
    return (value or "untitled")[:limit]


def download_paper(paper: dict[str, Any], pdf_dir: Path, timeout: float) -> dict[str, Any]:
    pdf_url = (paper.get("openAccessPdf") or {}).get("url")
    status, filename, error = "not_available_via_api", "", ""
    if pdf_url:
        year = paper.get("year") or "unknown-year"
        filename = f"{year} - {safe_name(paper.get('title') or 'untitled')} [{paper['paperId'][:10]}].pdf"
        destination = pdf_dir / filename
        try:
            if destination.exists():
                with destination.open("rb") as existing:
                    status = "downloaded" if existing.read(5) == b"%PDF-" else status
            if status != "downloaded":
                with api_request(pdf_url, None, timeout) as response:
                    data = response.read()
                    content_type = response.headers.get("Content-Type", "")
                if data[:5] == b"%PDF-":
                    destination.write_bytes(data)
                    status = "downloaded"
                else:
                    status, filename = "invalid_non_pdf_response", ""
                    error = f"content-type={content_type}; bytes={len(data)}"
        except Exception as exc:
            status, filename = "download_failed", ""
            error = f"{type(exc).__name__}: {exc}"
    return {
        "paperId": paper.get("paperId"), "title": paper.get("title"),
        "year": paper.get("year"), "publicationDate": paper.get("publicationDate"),
        "venue": paper.get("venue"), "semanticScholarUrl": paper.get("url"),
        "doi": (paper.get("externalIds") or {}).get("DOI"),
        "openAccessPdfUrl": pdf_url, "pdfStatus": status,
        "localFilename": filename, "error": error,
    }


def write_metadata(output: Path, author: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    (output / "manifest.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with (output / "manifest.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    statuses = ("downloaded", "not_available_via_api", "invalid_non_pdf_response", "download_failed")
    counts = {status: sum(row["pdfStatus"] == status for row in rows) for status in statuses}
    (output / "README.txt").write_text(f"""Papers by {author['name']}

Semantic Scholar author: {author['url']}
API records found: {len(rows)}
Open-access PDFs downloaded: {counts['downloaded']}
No open-access PDF exposed by API: {counts['not_available_via_api']}
Non-PDF responses: {counts['invalid_non_pdf_response']}
Download failures: {counts['download_failed']}

Only URLs returned in Semantic Scholar's openAccessPdf field were attempted.
See manifest.csv or manifest.json for the status of every publication.
""", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("author_id", help="Semantic Scholar author ID")
    parser.add_argument("-o", "--output", type=Path, help="output directory")
    parser.add_argument("--workers", type=int, default=6, help="parallel downloads (default: 6)")
    parser.add_argument("--timeout", type=float, default=30, help="request timeout in seconds")
    parser.add_argument("--no-zip", action="store_true", help="do not create a ZIP archive")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
    author = fetch_author(args.author_id, api_key, args.timeout)
    output = args.output or Path(f"{safe_name(author['name']).replace(' ', '_')}_papers")
    pdf_dir = output / "papers"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    papers = fetch_papers(args.author_id, api_key, args.timeout)
    if not papers:
        raise SystemExit("No papers found for this author ID.")
    print(f"Found {len(papers)} papers for {author['name']}.")
    rows: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
        futures = [executor.submit(download_paper, paper, pdf_dir, args.timeout) for paper in papers]
        for index, future in enumerate(concurrent.futures.as_completed(futures), 1):
            row = future.result()
            rows.append(row)
            print(f"[{index}/{len(papers)}] {row['pdfStatus']}: {row['title']}")
    rows.sort(key=lambda row: ((row["year"] or 0), row["title"] or ""), reverse=True)
    write_metadata(output, author, rows)
    if not args.no_zip:
        archive = shutil.make_archive(str(output), "zip", root_dir=output.parent, base_dir=output.name)
        print(f"Created {archive}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
