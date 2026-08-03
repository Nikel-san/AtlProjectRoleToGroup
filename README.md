# AtlProjectRoleToGroup

A Python script for migrating direct Jira project-role user assignments to a group-based assignment.

## Getting started

- Ensure Python 3.10 or newer is installed.
- Install the runtime dependency:

```bash
pip install requests
```

- Run the script with:

```bash
python AtlProjectRoleToGroup.py -p ABC -r "Developers" -g "jira-abc-developers"
```

- Use --dry-run to preview the changes without applying them.
