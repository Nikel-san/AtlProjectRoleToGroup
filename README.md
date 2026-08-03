# AtlProjectRoleToGroup

Migrate direct Jira project-role user assignments to a group-based assignment.

This script connects to a Jira Cloud site, resolves the requested project role, identifies direct user assignments, adds those users to a target group, adds the group to the role, and removes the direct user assignments.

## Requirements

- Python 3.10+ (or compatible)
- `requests` Python package
- Network access to your Atlassian site
- Valid Jira API credentials for Basic auth

## Environment variables

The script supports the following environment variables as fallbacks for command-line arguments:

- `ATLASSIAN_SITE` - Atlassian site URL, for example `https://your-site.atlassian.net`
- `JIRA_EMAIL` - Jira API user email
- `JIRA_PAT` - Jira API token

Legacy fallback names are also accepted:

- `ATLASSIAN_USER`
- `ATLASSIAN_TOKEN`

## Usage

```powershell
python AtlProjectRoleToGroup.py -p ABC -r "Developers" -g "jira-abc-developers"
```

Dry-run mode is the default. It writes a CSV report of the planned actions without changing the role assignments.

To actually apply the migration, omit `--dry-run`:

```powershell
python AtlProjectRoleToGroup.py -p ABC -r "Developers" -g "jira-abc-developers" --out results.csv
```

## Options

- `-s`, `--site` : Atlassian site URL (env: `ATLASSIAN_SITE`)
- `-u`, `--user` : Jira API user email (env: `JIRA_EMAIL`, legacy `ATLASSIAN_USER`)
- `-t`, `--token` : Jira API token (env: `JIRA_PAT`, legacy `ATLASSIAN_TOKEN`)
- `-p`, `--project` : Project key to target
- `-r`, `--role` : Project role name to migrate
- `-g`, `--group` : Target group name to add users to
- `--dry-run` : Preview the planned actions without making changes (default behavior)
- `--out` : CSV file to write results to

## Output

The script writes a CSV file with these columns:

- `accountId`
- `displayName`
- `action`
- `status`

Each row records whether the user was processed, skipped, or failed during the migration.
