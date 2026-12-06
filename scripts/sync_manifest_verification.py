"""Write verified hash and page count back to a local report manifest."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--ingested", type=Path, required=True)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    ingested = json.loads(args.ingested.read_text(encoding="utf-8"))
    reports = {item["report_year"]: item for item in ingested["reports"]}
    for report in manifest["reports"]:
        verified = reports[report["report_year"]]
        report["expected_sha256"] = verified["sha256"]
        report["expected_page_count"] = verified["page_count"]
    args.manifest.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"updated {args.manifest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
