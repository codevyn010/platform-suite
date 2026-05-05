"""
Promote an existing user to the 'admin' role.

Usage:
    python scripts/promote_to_admin.py <email>
"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.chdir(os.path.join(os.path.dirname(__file__), '..'))

from app.core.config import settings
from app.db.session import create_standalone_client


async def promote_user(email: str):
    """Promote a user to admin role by email address."""
    client = create_standalone_client()
    db = client[settings.DATABASE_NAME]
    users = db["users"]

    user = await users.find_one({"email": email})
    if not user:
        print(f"No user found with email: {email}")
        client.close()
        return False

    current_role = user.get("role", "unknown")
    if current_role == "admin":
        print(f"User '{user['full_name']}' ({email}) is already an admin.")
        client.close()
        return True

    from datetime import datetime, timezone
    result = await users.update_one(
        {"_id": user["_id"]},
        {"$set": {"role": "admin", "updated_at": datetime.now(timezone.utc)}}
    )

    if result.modified_count == 1:
        print(f"Promoted '{user['full_name']}' ({email}) from '{current_role}' to 'admin'")
    else:
        print(f"Failed to update user.")

    client.close()
    return result.modified_count == 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/promote_to_admin.py <email>")
        sys.exit(1)

    email = sys.argv[1]
    print(f"Promoting user '{email}' to admin...")
    success = asyncio.run(promote_user(email))
    sys.exit(0 if success else 1)
