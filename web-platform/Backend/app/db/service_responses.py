"""
Database operations for service_responses collection.
Handles CRUD operations for external service API call records.
"""
from typing import Optional
from datetime import datetime
from bson import ObjectId

from app.db.session import get_collection
from app.models.service_response import ServiceResponse, ServiceResponseCreate, ServiceResponseUpdate
from app.core.logger import get_logger, debug_log

logger = get_logger(__name__)


async def create_service_response(
    service_response: ServiceResponseCreate
) -> ServiceResponse:
    """
    Create a new service response record.
    
    Args:
        service_response: Service response data to create
    
    Returns:
        Created service response with MongoDB ID
    """
    collection = get_collection("service_responses")
    
    document = {
        **service_response.model_dump(),
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    
    result = await collection.insert_one(document)
    
    debug_log(f"Created service response record: {result.inserted_id}", logger)
    
    # Fetch and return the created document
    created_doc = await collection.find_one({"_id": result.inserted_id})
    if created_doc:
        created_doc["_id"] = str(created_doc["_id"])
        return ServiceResponse(**created_doc)
    raise Exception("Failed to retrieve created service response")


async def update_service_response(
    response_id: str,
    update_data: ServiceResponseUpdate
) -> Optional[ServiceResponse]:
    """
    Update a service response record.
    
    Args:
        response_id: MongoDB document ID
        update_data: Fields to update
    
    Returns:
        Updated service response or None if not found
    """
    collection = get_collection("service_responses")
    
    update_dict = {
        k: v for k, v in update_data.model_dump(exclude_unset=True).items() if v is not None
    }
    
    if not update_dict:
        return None
    
    update_dict["updated_at"] = datetime.utcnow()
    
    result = await collection.update_one(
        {"_id": ObjectId(response_id)},
        {"$set": update_dict}
    )
    
    if result.matched_count == 0:
        debug_log(f"Warning: Service response not found: {response_id}", logger)
        return None
    
    debug_log(f"Updated service response: {response_id}", logger)
    
    # Fetch and return the updated document
    updated_doc = await collection.find_one({"_id": ObjectId(response_id)})
    if updated_doc:
        updated_doc["_id"] = str(updated_doc["_id"])
        return ServiceResponse(**updated_doc)
    return None
