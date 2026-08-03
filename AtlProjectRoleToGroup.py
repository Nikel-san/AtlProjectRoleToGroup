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


DEFAULT_OUTPUT_NAME = "atl_role_to_group.csv"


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


def pick_setting(cli_value: str | None, *env_names: str) -> str | None:
    if cli_value is not None and str(cli_value).strip():
        return str(cli_value).strip()

    for env_name in env_names:
        env_value = os.getenv(env_name)
        if env_value is not None and str(env_value).strip():
            return str(env_value).strip()

    return None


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
    parser.add_argument("-s", "--site", default=None, help="Atlassian site URL (env: ATLASSIAN_SITE)")
    parser.add_argument("-u", "--user", default=None, help="API user email (env: JIRA_EMAIL, legacy ATLASSIAN_USER)")
    parser.add_argument("-t", "--token", default=None, help="API token (env: JIRA_PAT, legacy ATLASSIAN_TOKEN)")
    parser.add_argument("-p", "--project", required=True, help="Project key")
    parser.add_argument("-r", "--role", required=True, help="Role name")
    parser.add_argument("-g", "--group", help="Target group name")
    parser.add_argument("--dry-run", action="store_true", help="Report only; no changes")
    parser.add_argument("--out", help="CSV output file")
    return parser.parse_args(argv)


def build_headers() -> list[str]:
    return ["accountId", "displayName", "action", "status"]


def write_csv(rows: list[dict[str, str]], out_path: Path) -> None:
    with out_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=build_headers())
        writer.writeheader()
        writer.writerows(rows)


def select_target_group(actors: list[dict[str, Any]], requested_group: str | None, role_name: str, project_key: str) -> str:
    group_actors = [actor for actor in actors if actor.get("type") == "atlassian-group-role-actor"]
    group_names = [actor.get("name") for actor in group_actors if actor.get("name")]

    if requested_group:
        return requested_group

    if len(group_names) == 1:
        return group_names[0]

    if len(group_names) == 0:
        raise ScriptError(
            f"No group is currently assigned to role '{role_name}' on project {project_key}. Please specify -g/--group."
        )

    raise ScriptError(
        f"Multiple groups assigned to role '{role_name}' on project {project_key}: {', '.join(group_names)}. Please specify -g/--group to select one."
    )


def filter_direct_user_actors(actors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    direct_actors: list[dict[str, Any]] = []
    for actor in actors:
        if actor.get("type") != "atlassian-user-role-actor":
            continue

        normalized_actor = dict(actor)
        account_id = actor.get("accountId")
        actor_user = actor.get("actorUser")
        if not account_id and isinstance(actor_user, dict):
            account_id = actor_user.get("accountId")
        if account_id:
            normalized_actor["accountId"] = account_id

        direct_actors.append(normalized_actor)

    return direct_actors


def get_role_id(site: str, user: str, token: str, project_key: str, role_name: str) -> str:
    response = request_with_retries(
        "GET",
        f"{site}/rest/api/3/project/{project_key}/role",
        auth=(user, token),
        timeout=30,
    )
    payload = response.json()
    role_value = payload.get(role_name)
    if isinstance(role_value, str) and role_value:
        if role_value.isdigit():
            return role_value
        return role_value.rstrip("/").rsplit("/", 1)[-1]

    if isinstance(payload, dict):
        available = sorted(payload.keys())
        if available:
            raise ScriptError(f"Role '{role_name}' was not found. Available roles: {', '.join(available)}")

    raise ScriptError(f"Role '{role_name}' was not found")


def get_role_members(site: str, user: str, token: str, project_key: str, role_id: str) -> list[dict[str, Any]]:
    response = request_with_retries(
        "GET",
        f"{site}/rest/api/3/project/{project_key}/role/{role_id}",
        auth=(user, token),
        timeout=30,
    )
    payload = response.json()
    actors = payload.get("actors", [])
    if isinstance(actors, list):
        return actors
    return []


def add_user_to_group(site: str, user: str, token: str, group_name: str, account_id: str) -> None:
    request_with_retries(
        "POST",
        f"{site}/rest/api/3/group/user?groupname={group_name}",
        auth=(user, token),
        json={"accountId": account_id},
        timeout=30,
    )


def add_group_to_role(site: str, user: str, token: str, project_key: str, role_id: str, group_name: str) -> None:
    request_with_retries(
        "POST",
        f"{site}/rest/api/3/project/{project_key}/role/{role_id}",
        auth=(user, token),
        json={"group": [group_name]},
        timeout=30,
    )


def remove_user_from_role(site: str, user: str, token: str, project_key: str, role_id: str, account_id: str) -> None:
    request_with_retries(
        "DELETE",
        f"{site}/rest/api/3/project/{project_key}/role/{role_id}?user={account_id}",
        auth=(user, token),
        timeout=30,
    )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        site_value = pick_setting(args.site, "ATLASSIAN_SITE")
        user_value = pick_setting(args.user, "JIRA_EMAIL", "ATLASSIAN_USER")
        token_value = pick_setting(args.token, "JIRA_PAT", "ATLASSIAN_TOKEN")

        if not site_value:
            error("Site is required. Provide it via --site or ATLASSIAN_SITE.")
            return 2
        if not user_value:
            error("User is required. Provide it via --user or JIRA_EMAIL (legacy ATLASSIAN_USER).")
            return 2
        if not token_value:
            error("Token is required. Provide it via --token or JIRA_PAT (legacy ATLASSIAN_TOKEN).")
            return 2

        site = normalize_site(site_value)
        output_path = Path(args.out) if args.out else get_available_filename(Path.cwd(), DEFAULT_OUTPUT_NAME)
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

        role_id = get_role_id(site, user_value, token_value, args.project, args.role)
        actors = get_role_members(site, user_value, token_value, args.project, role_id)
        if not target_group:
            target_group = select_target_group(actors, None, args.role, args.project)
        direct_actors = filter_direct_user_actors(actors)

        if not args.dry_run:
            add_group_to_role(site, user_value, token_value, args.project, role_id, target_group)

        rows: list[dict[str, str]] = []
        added_to_group = 0
        removed_from_role = 0
        skipped = 0
        errors = 0

        for actor in direct_actors:
            account_id = actor.get("accountId")
            if not account_id:
                skipped += 1
                continue

            action = "skip"
            status = "skipped"
            try:
                if not args.dry_run:
                    add_user_to_group(site, user_value, token_value, target_group, account_id)
                    remove_user_from_role(site, user_value, token_value, args.project, role_id, account_id)
                action = "role-to-group"
                status = "dry-run" if args.dry_run else "done"
                added_to_group += 1
                removed_from_role += 1
            except requests.RequestException as exc:
                error(f"Failed for account {account_id}: {exc}")
                action = "error"
                status = "error"
                errors += 1
            except ScriptError as exc:
                error(str(exc))
                action = "error"
                status = "error"
                errors += 1

            rows.append({
                "accountId": str(account_id),
                "displayName": str(actor.get("displayName", "")),
                "action": action,
                "status": status,
            })

        write_csv(rows, output_path)
        success(f"CSV written to {output_path}")
        print("Summary")
        print("-------")
        print(f"Users processed: {len(direct_actors)}")
        print(f"Added to group: {added_to_group}")
        print(f"Removed from role: {removed_from_role}")
        print(f"Skipped: {skipped}")
        print(f"Errors: {errors}")
        return 0
    except ScriptError as exc:
        error(str(exc))
        return 2
    except requests.RequestException as exc:
        error(f"Request failed: {exc}")
        return 2


if __name__ == "__main__":
    main()
