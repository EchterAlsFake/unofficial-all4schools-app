"""Record and apply the requested release identity in a disposable CI checkout."""

import argparse
import json
import os
from pathlib import Path
import re


DESKTOP = [
    dict(platform="Windows", runner="windows-latest", artifact="Planstunde-windows-x86_64.zip"),
    dict(platform="macOS", runner="macos-15", artifact="Planstunde-macos-arm64.dmg"),
    dict(platform="Linux", runner="ubuntu-24.04", artifact="Planstunde-linux-x86_64.tar.xz"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("channel", choices=("stable", "beta"))
    parser.add_argument("--stamp", action="store_true")
    parser.add_argument("--platforms", choices=("all", "linux-macos", "linux"), default="all")
    args = parser.parse_args()
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", args.version
                        ) or max(map(int, args.version.split("."))) > 65535:
        parser.error("Use a three-part numeric version with components up to 65535")
    if args.stamp:
        path = Path("src/all4schools/__init__.py")
        content, count = re.subn(r'^__version__ = "[0-9.]+"$', f'__version__ = "{args.version}"',
                                 path.read_text(), flags=re.MULTILINE)
        if count != 1:
            raise ValueError("Expected exactly one application version declaration")
        path.write_text(content, encoding="utf-8")
    selected = {"all": {"Windows", "macOS", "Linux"}, "linux-macos": {"Linux", "macOS"}, "linux": {"Linux"}}
    matrix = [item for item in DESKTOP if item["platform"] in selected[args.platforms]]
    if not args.stamp and "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("matrix=" + json.dumps(matrix), file=output)
    print(json.dumps({"version": args.version, "channel": args.channel,
                      "packages": [item["artifact"] for item in matrix]}))


if __name__ == "__main__":
    main()
