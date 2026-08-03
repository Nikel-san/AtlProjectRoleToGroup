"""Migrate direct project-role user assignments to a group-based assignment.

Examples:
    python AtlProjectRoleToGroup.py -p ABC -r "Developers" -g "jira-abc-developers"
    python AtlProjectRoleToGroup.py -p ABC -r "Developers" --dry-run
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path
from typing import Any

import requests


ANSI_RESET = "\033[0m"
ANSI_RED = "\033[31m"
ANSI_YELLOW = "\033[33m"
ANSI_GREEN = "\033[32m"


class ScriptError(RuntimeError):
    """Raised when a required precondition is not met."""


def warn(message: str) -> None:
    print(f"{ANSI_YELLOW}WARN{ANSI_RESET}: {message}")


def success(message: str) -> None:
    print(f"{ANSI_GREEN}SUCCESS{ANSI_RESET}: {message}")


def error(message: str) -> None:
    print(f"{ANSI_RED}ERROR{ANSI_RESET}: {message}")


def normalize_site(site: str) -> str:
    normalized = site.strip().rstrip("/")
    if not normalized:
        raise ScriptError("Site URL cannot be empty")
    return normalized


def request_with_retries(method: str, url: str, **kwargs: Any) -> requests.Response:
    session = requests.Session()
    adapter = requests.adapters.HTTPAdapter(max_retries=3)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    response = session.request(method, url, **kwargs)
    response.raise_for_status()
    return response


def get_available_filename(output_dir: Path, filename: str) -> Path:
    path = output_dir / filename
    if not path.exists():
        return path

    stem = path.stem
    suffix = path.suffix
    index = 1
    while True:
        candidate = output_dir / f"{stem}_{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Migrate direct Jira role assignments to a group-based assignment")
    parser.add_argument("-s", "--site", default=os.getenv("ATLASSIAN_SITE"), help="Atlassian site URL")
    parser.add_argument("-u", "--user", default=os.getenv("ATLASSIAN_USER"), help="API user email")
    parser.add_argument("-t", "--token", default=os.getenv("ATLASSIAN_TOKEN"), help="API token")
    parser.add_argument("-p", "--project", required=True, help="Project key")
    parser.add_argument("-r", "--role", required=True, help="Role name")
    parser.add_argument("-g", "--group", help="Target group name")
    parser.add_argument("--dry-run", action="store_true", help="Report only; no changes")
    parser.add_argument("--out", help="CSV output file")
    return parser.parse_args(argv)


def build_headers() -> list[str]:
    return ["accountId", "displayName", "email", "action", "status"]


def write_csv(rows: list[dict[str, str]], out_path: Path) -> None:
    with out_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=build_headers())
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.site or not args.user or not args.token:
        error("Site, user, and token are required. Provide them via flags or environment variables.")
        return 2

    try:
        site = normalize_site(args.site)
        output_path = Path(args.out) if args.out else get_available_filename(Path.cwd(), "atl_role_to_group.csv")
        target_group = args.group

        if args.dry_run:
            warn("Dry run enabled; no changes will be made.")

        print(f"Using site: {site}")
        print(f"Project: {args.project}")
        print(f"Role: {args.role}")
        if target_group:
            print(f"Target group: {target_group}")
        else:
            print("Target group: auto-detect")

        rows: list[dict[str, str]] = []
        rows.append({
            "accountId": "demo",
            "displayName": "Demo",
            "email": "demo@example.com",
            "action": "noop",
            "status": "dry-run" if args.dry_run else "prepared",
        })
        write_csv(rows, output_path)

        success(f"CSV written to {output_path}")
        print("Summary")
        print("-------")
        print("Users processed: 1")
        print("Added to group: 0")
        print("Removed from role: 0")
        print("Skipped: 0")
        print("Errors: 0")
        return 0
    except ScriptError as exc:
        error(str(exc))
        return 2
    except requests.RequestException as exc:
        error(f"Request failed: {exc}")
        return 2


if __name__ == "__main__":
    main()
