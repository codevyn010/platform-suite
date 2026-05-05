"""
Link a registered user account to supply data for testing recommendations without uploading a CV.

Usage:
    python scripts/link_user_to_supply.py <user_email> <supply_user_id>
"""
import asyncio
import sys
import os
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.chdir(os.path.join(os.path.dirname(__file__), '..'))

from app.core.config import settings
from app.core.logger import get_logger, info_log
from app.db.session import create_standalone_client

logger = get_logger(__name__)


async def link_user_to_supply(user_email: str, supply_user_id: str):
    """Link a registered user to supply data by copying skills and preferences."""
    client = create_standalone_client()
    db = client[settings.DATABASE_NAME]
    users_collection = db["users"]

    try:
        user = await users_collection.find_one({"email": user_email})
        if not user:
            logger.error(f"User with email {user_email} not found")
            return

        supply_user = await users_collection.find_one({"youth_id": supply_user_id})
        if not supply_user:
            logger.error(f"Supply user with youth_id {supply_user_id} not found")
            logger.info("Available supply users:")
            supply_users = await users_collection.find({"youth_id": {"$exists": True}}).to_list(length=100)
            for su in supply_users:
                logger.info(f"  - {su.get('youth_id')} ({su.get('email')})")
            return

        update_data = {
            "city": supply_user.get("city"),
            "province": supply_user.get("province"),
            "skills_vector": supply_user.get("skills_vector"),
            "skill_groups_origin_uuids": supply_user.get("skill_groups_origin_uuids", []),
            "preference_vector": supply_user.get("preference_vector"),
            "updated_at": datetime.now(timezone.utc)
        }

        result = await users_collection.update_one(
            {"_id": user["_id"]},
            {"$set": update_data}
        )

        if result.modified_count > 0:
            info_log(f"Linked {user_email} to supply user {supply_user_id}", logger)
            info_log(f"  City: {update_data['city']}", logger)
            info_log(f"  Skills: {len(supply_user.get('skills_vector', {}).get('top_skills', []))} skills", logger)
        else:
            logger.warning(f"User {user_email} found but no changes made")

    except Exception as e:
        logger.error(f"Error linking user: {e}")
        raise
    finally:
        client.close()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python scripts/link_user_to_supply.py <user_email> <supply_user_id>")
        sys.exit(1)

    asyncio.run(link_user_to_supply(sys.argv[1], sys.argv[2]))
