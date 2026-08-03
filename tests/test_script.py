import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import AtlProjectRoleToGroup as script


def test_normalize_site_strips_trailing_slash() -> None:
    assert script.normalize_site("https://example.atlassian.net/") == "https://example.atlassian.net"


def test_get_available_filename_uses_next_available_name(tmp_path: Path) -> None:
    output = tmp_path / "atl_role_to_group.csv"
    output.write_text("existing", encoding="utf-8")
    assert script.get_available_filename(tmp_path, "atl_role_to_group.csv") == tmp_path / "atl_role_to_group_1.csv"


def test_parse_args_defaults_to_dry_run_false() -> None:
    args = script.parse_args(["-p", "ABC", "-r", "Developers", "-g", "jira-abc-developers"])
    assert args.dry_run is False


def test_parse_args_accepts_dry_run() -> None:
    args = script.parse_args(["-p", "ABC", "-r", "Developers", "-g", "jira-abc-developers", "--dry-run"])
    assert args.dry_run is True
