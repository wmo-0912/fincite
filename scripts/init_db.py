"""Initialize the FinCite MySQL schema."""

from __future__ import annotations

import sys
from pathlib import Path

from fincite.config import get_settings
from fincite.storage.mysql import MySQLDatabase


def main() -> int:
    settings = get_settings()
    database = MySQLDatabase(settings)
    database.initialize(Path("database/schema.sql"))
    print(f"initialized MySQL database {settings.mysql_database}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
