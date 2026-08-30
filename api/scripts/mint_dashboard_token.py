"""Mint a JWT for dashboard/read-API auth (SPEC.md §6: "dashboard endpoints
authenticate with a JWT bearer token"). There's no login endpoint — no user
table exists, and §2 rules out a signup/team-invite system — so this is the
bootstrap path, the same shape as scripts/seed_project.py for API keys.

Usage: uv run python scripts/mint_dashboard_token.py <project_id> [--expires-days 30]
"""

import argparse
import uuid
from datetime import timedelta

from caliper.auth import create_dashboard_token


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("project_id", type=uuid.UUID)
    parser.add_argument("--expires-days", type=int, default=30)
    args = parser.parse_args()

    token = create_dashboard_token(args.project_id, expires_in=timedelta(days=args.expires_days))
    print(token)


if __name__ == "__main__":
    main()
