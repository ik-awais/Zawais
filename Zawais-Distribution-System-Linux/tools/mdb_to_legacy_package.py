#!/usr/bin/env python3
"""Convert every table in a Microsoft Access database to a portable .zdsx archive."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from distsystem.exchange import create_legacy_mdb_package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", help="Path to the original .mdb/.accdb file")
    parser.add_argument("-o", "--output", default=None, help="Output .zdsx file")
    args = parser.parse_args()
    source = Path(args.database)
    target = Path(args.output) if args.output else source.with_suffix(".legacy.zdsx")
    details = create_legacy_mdb_package(source, target)
    print(f"Created: {target}")
    print(f"Tables: {len(details['tables'])}")
    print(f"Records: {sum(int(t.get('row_count', 0)) for t in details['tables'])}")


if __name__ == "__main__":
    main()
