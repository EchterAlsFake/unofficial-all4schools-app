"""Write and verify a SHA-256 checksum for a completed release file."""

import argparse
from hashlib import file_digest
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    artifact = args.artifact
    with artifact.open("rb") as handle:
        digest = file_digest(handle, "sha256").hexdigest()
    content = f"{digest}  {artifact.name}\n"
    manifest = artifact.with_name(artifact.name + ".sha256")
    if args.verify:
        if manifest.read_text(encoding="ascii") != content:
            raise SystemExit(f"Checksum mismatch: {artifact.name}")
        print(f"SHA-256 verified: {artifact.name}")
    else:
        manifest.write_text(content, encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
