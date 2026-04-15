from __future__ import annotations

import argparse
from pathlib import Path
import tarfile
import zipfile


def make_zip(source: Path, destination: Path) -> None:
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in source.rglob("*"):
            archive.write(path, path.relative_to(source.parent))


def make_targz(source: Path, destination: Path) -> None:
    with tarfile.open(destination, "w:gz") as archive:
        archive.add(source, arcname=source.name)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create release archives for TouchCam builds.")
    parser.add_argument("--source", required=True, help="Build output directory to archive.")
    parser.add_argument("--name", required=True, help="Output artifact name without extension.")
    parser.add_argument(
        "--format",
        required=True,
        choices=("zip", "tar.gz"),
        help="Archive format.",
    )
    parser.add_argument(
        "--output",
        default="dist-artifacts",
        help="Directory where archive files should be written.",
    )
    args = parser.parse_args()

    source = Path(args.source).resolve()
    if not source.exists() or not source.is_dir():
        raise SystemExit(f"Build directory not found: {source}")

    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.format == "zip":
        destination = output_dir / f"{args.name}.zip"
        make_zip(source, destination)
    else:
        destination = output_dir / f"{args.name}.tar.gz"
        make_targz(source, destination)

    print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
