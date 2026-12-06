"""Download reports declared in a JSON manifest.

The source URL in the manifest determines provenance. The script records the
actual file hash after download and never invents a page count.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

from fincite.ingestion.manifest import ReportManifest
from fincite.ingestion.pdf import sha256_file


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def download(url: str, destination: Path, *, force: bool) -> bool:
    if destination.exists() and not force:
        print(f"skip existing {destination}")
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; FinCite/0.1)",
            "Referer": "https://data.eastmoney.com/",
        },
    )
    temp = destination.with_suffix(destination.suffix + ".part")
    with urllib.request.urlopen(request, timeout=120) as response, temp.open("wb") as handle:
        content_type = response.headers.get("Content-Type", "")
        if "pdf" not in content_type.lower():
            raise ValueError(f"unexpected content type for {url}: {content_type}")
        while block := response.read(1024 * 1024):
            handle.write(block)
    if temp.read_bytes()[:4] != b"%PDF":
        temp.unlink(missing_ok=True)
        raise ValueError(f"downloaded file is not a PDF: {url}")
    temp.replace(destination)
    print(f"downloaded {destination}")
    return True


def main() -> int:
    args = parse_args()
    manifest = ReportManifest.load(args.manifest)
    raw_dir = args.data_dir / "raw_pdfs" / "midea"
    verification = []
    for source in manifest.reports:
        path = raw_dir / source.file_name
        download(source.source_url, path, force=args.force)
        verification.append(
            {
                "report_year": source.report_year,
                "file_name": source.file_name,
                "source_name": source.source_name,
                "source_url": source.source_url,
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
        )
        time.sleep(0.5)
    output = args.data_dir / "manifests" / "download_verification.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps({"reports": verification}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
