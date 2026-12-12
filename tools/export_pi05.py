"""Package already exported OpenPI inference weights and robot adapters."""
import argparse
from pathlib import Path

from src.policy import export, freeze, load_package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    pack = sub.add_parser("pack")
    pack.add_argument("source", type=Path)
    pack.add_argument("package", type=Path)
    pack.add_argument("--profiles", type=Path, nargs="+", required=True)
    promote = sub.add_parser("freeze")
    promote.add_argument("candidate", type=Path)
    promote.add_argument("package", type=Path)
    promote.add_argument("--acceptance", type=Path, required=True)
    sub.add_parser("verify").add_argument("package", type=Path)
    args = parser.parse_args()
    if args.mode == "pack":
        export(args.source, args.package, args.profiles)
    elif args.mode == "freeze":
        freeze(args.candidate, args.package, args.acceptance)
    result = load_package(args.package)
    print(result["status"], result["deployment_id"], *result["profiles"])


if __name__ == "__main__":
    main()
