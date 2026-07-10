# Semantic Scholar Paper Downloader

Download every open-access PDF that Semantic Scholar exposes for an author,
then create CSV/JSON manifests and a ZIP archive. Papers without an accessible
PDF remain in the manifests with a clear status.

The downloader uses only Python's standard library and does not bypass paywalls.

## Quick start

Find the numeric author ID in a Semantic Scholar profile URL, then run:

```bash
python3 paper_downloader.py 47965122
```

The command creates an author-named directory containing validated PDFs,
`manifest.csv`, `manifest.json`, a download summary, and a ZIP archive.

## Installation

Run directly with Python 3.10 or newer, or install the CLI locally:

```bash
python3 -m pip install .
paper-downloader 47965122
```

No third-party runtime packages are required.

## Options

```text
usage: paper_downloader.py [-h] [-o OUTPUT] [--workers WORKERS]
                           [--timeout TIMEOUT] [--no-zip] author_id
```

- `-o, --output`: choose the output directory.
- `--workers`: set concurrent downloads; the default is 6.
- `--timeout`: set the request timeout in seconds; the default is 30.
- `--no-zip`: keep the output directory without creating a ZIP.

Set `SEMANTIC_SCHOLAR_API_KEY` to use an API key. Re-running a command resumes
the job by retaining already validated PDFs.

## Download statuses

- `downloaded`: a response with a valid PDF signature was saved.
- `not_available_via_api`: Semantic Scholar returned no open-access PDF URL.
- `invalid_non_pdf_response`: the URL returned a non-PDF format.
- `download_failed`: the remote server rejected or failed the request.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT
