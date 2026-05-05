"""
Load dummy data from JSONL files into MongoDB.

Usage:
    python scripts/load_dummy_data.py
"""
import asyncio
import json
import os
import sys
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.chdir(os.path.join(os.path.dirname(__file__), '..'))

from app.core.config import settings
from app.core.logger import get_logger, info_log
from app.db.session import create_standalone_client

logger = get_logger(__name__)


async def load_jsonl_collection(file_path: str, collection_name: str, id_field: str, *, on_new_doc=None):
    """
    Generic loader: upsert JSONL records into a MongoDB collection.

    Args:
        file_path: Path to the .jsonl file
        collection_name: Target MongoDB collection
        id_field: Field used to detect duplicates (e.g. "uuid" or "youth_id")
        on_new_doc: Optional callable(line_data) -> dict to transform new docs before insert
    """
    if not os.path.exists(file_path):
        logger.error(f"File not found: {file_path}")
        return

    client = create_standalone_client()
    db = client[settings.DATABASE_NAME]
    collection = db[collection_name]

    info_log(f"Loading {collection_name} from: {file_path}", logger)
    loaded, updated = 0, 0

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    data["updated_at"] = datetime.now(timezone.utc)

                    existing = await collection.find_one({id_field: data.get(id_field)})
                    if existing:
                        await collection.update_one(
                            {"_id": existing["_id"]},
                            {"$set": data}
                        )
                        updated += 1
                    else:
                        data["created_at"] = datetime.now(timezone.utc)
                        if on_new_doc:
                            data = on_new_doc(data)
                        await collection.insert_one(data)
                        loaded += 1

                except (json.JSONDecodeError, Exception) as e:
                    logger.error(f"Error on line {line_num}: {e}")

        total = await collection.count_documents({})
        info_log(f"{collection_name}: {loaded} new, {updated} updated, {total} total", logger)
    finally:
        client.close()


def _prepare_supply_user(data):
    """Add a dummy email for supply-data users that lack one."""
    youth_id = data.get("youth_id", "unknown")
    if not data.get("email"):
        data["email"] = f"{youth_id}@dummy.example.com"
    return data


async def main():
    project_root = Path(__file__).parent.parent.parent
    data_dir = project_root / "data"

    demand_file = data_dir / "demand.jsonl"
    if demand_file.exists():
        await load_jsonl_collection(str(demand_file), "jobs", "uuid")

    supply_file = data_dir / "supply.jsonl"
    if supply_file.exists():
        await load_jsonl_collection(
            str(supply_file), "users", "youth_id",
            on_new_doc=_prepare_supply_user
        )


if __name__ == "__main__":
    asyncio.run(main())
