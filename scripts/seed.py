"""Command line corpus seeder: seeds tenants, users, and documents."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.seed_data import seed_all  # noqa: E402


def main() -> None:
    result = seed_all()
    print(
        f"seeded {result['tenants']} tenant(s), "
        f"{result['users']} user(s), {result['documents']} document(s)"
    )


if __name__ == "__main__":
    main()
