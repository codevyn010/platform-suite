"""
Admin routes for platform management.
All endpoints require the 'admin' role.
"""
from fastapi import APIRouter, HTTPException, status, Depends, Query
from datetime import datetime, timezone
from bson import ObjectId
from typing import Optional, List, Dict, Any

from app.api.deps import require_role
from app.db.session import get_collection, check_db_health
from app.core.logger import get_logger, info_log

logger = get_logger(__name__)

router = APIRouter()

# All routes in this file require admin role
admin_user = require_role("admin")


# ──────────────────────────────────────────────
# OVERVIEW / STATS
# ──────────────────────────────────────────────

@router.get("/stats")
async def get_platform_stats(
    current_user: dict = Depends(admin_user)
) -> Dict[str, Any]:
    """
    Get platform-wide statistics for the admin overview.
    """
    users_collection = get_collection("users")
    jobs_collection = get_collection("jobs")

    try:
        # Total counts
        total_users = await users_collection.count_documents({})
        total_seekers = await users_collection.count_documents({"role": "seeker"})
        total_providers = await users_collection.count_documents({"role": "provider"})
        total_policy_makers = await users_collection.count_documents({"role": "policy_maker"})
        total_admins = await users_collection.count_documents({"role": "admin"})
        total_jobs = await jobs_collection.count_documents({})

        # Users with skills (completed onboarding)
        users_with_skills = await users_collection.count_documents({
            "$or": [
                {"mapped_skills": {"$exists": True, "$ne": []}},
                {"skills_vector.top_skills": {"$exists": True, "$ne": []}}
            ]
        })

        # Users with preferences
        users_with_preferences = await users_collection.count_documents({
            "preference_vector": {"$exists": True, "$ne": None}
        })

        # Users by location
        location_pipeline = [
            {"$match": {"city": {"$exists": True, "$ne": None}}},
            {"$group": {"_id": "$city", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 10}
        ]
        locations_cursor = users_collection.aggregate(location_pipeline)
        top_locations = []
        async for loc in locations_cursor:
            top_locations.append({"city": loc["_id"], "count": loc["count"]})

        # Recent registrations (last 7 days)
        from datetime import timedelta
        seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
        recent_registrations = await users_collection.count_documents({
            "created_at": {"$gte": seven_days_ago}
        })

        # Jobs by contract type
        contract_pipeline = [
            {"$group": {"_id": "$contract_type", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ]
        contracts_cursor = jobs_collection.aggregate(contract_pipeline)
        jobs_by_contract = []
        async for ct in contracts_cursor:
            jobs_by_contract.append({"type": ct["_id"], "count": ct["count"]})

        # Jobs by location
        job_location_pipeline = [
            {"$group": {"_id": "$location", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 10}
        ]
        job_locations_cursor = jobs_collection.aggregate(job_location_pipeline)
        jobs_by_location = []
        async for jl in job_locations_cursor:
            jobs_by_location.append({"location": jl["_id"], "count": jl["count"]})

        # DB health
        db_healthy = await check_db_health()

        return {
            "success": True,
            "overview": {
                "total_users": total_users,
                "total_seekers": total_seekers,
                "total_providers": total_providers,
                "total_policy_makers": total_policy_makers,
                "total_admins": total_admins,
                "total_jobs": total_jobs,
                "users_with_skills": users_with_skills,
                "users_with_preferences": users_with_preferences,
                "recent_registrations": recent_registrations,
            },
            "top_locations": top_locations,
            "jobs_by_contract": jobs_by_contract,
            "jobs_by_location": jobs_by_location,
            "system": {
                "db_healthy": db_healthy,
            }
        }

    except Exception as e:
        logger.error(f"Error fetching admin stats: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch stats: {str(e)}"
        )


# ──────────────────────────────────────────────
# USER MANAGEMENT
# ──────────────────────────────────────────────

@router.get("/users")
async def list_users(
    current_user: dict = Depends(admin_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    role: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
) -> Dict[str, Any]:
    """
    List all users with pagination, role filter, and search.
    """
    users_collection = get_collection("users")

    try:
        query = {}

        # Role filter
        if role and role != "all":
            query["role"] = role

        # Search by name or email
        if search:
            query["$or"] = [
                {"full_name": {"$regex": search, "$options": "i"}},
                {"email": {"$regex": search, "$options": "i"}},
            ]

        total = await users_collection.count_documents(query)

        cursor = users_collection.find(query).sort("created_at", -1).skip(skip).limit(limit)
        users = []
        async for user_doc in cursor:
            mapped_skills = user_doc.get("mapped_skills", [])
            skills_vector = user_doc.get("skills_vector", {})
            top_skills = skills_vector.get("top_skills", [])

            users.append({
                "id": str(user_doc["_id"]),
                "email": user_doc.get("email", ""),
                "full_name": user_doc.get("full_name", "N/A"),
                "role": user_doc.get("role", "unknown"),
                "phone": user_doc.get("phone"),
                "city": user_doc.get("city"),
                "province": user_doc.get("province"),
                "skills_count": len(mapped_skills) + len(top_skills),
                "has_preferences": user_doc.get("preference_vector") is not None,
                "created_at": user_doc.get("created_at", "").isoformat() if user_doc.get("created_at") else None,
                "updated_at": user_doc.get("updated_at", "").isoformat() if user_doc.get("updated_at") else None,
            })

        return {
            "success": True,
            "users": users,
            "total": total,
            "skip": skip,
            "limit": limit,
        }

    except Exception as e:
        logger.error(f"Error listing users: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list users: {str(e)}"
        )


@router.get("/users/{user_id}")
async def get_user_detail(
    user_id: str,
    current_user: dict = Depends(admin_user),
) -> Dict[str, Any]:
    """
    Get detailed user profile for admin viewing.
    """
    users_collection = get_collection("users")

    try:
        user_doc = await users_collection.find_one({"_id": ObjectId(user_id)})
        if not user_doc:
            raise HTTPException(status_code=404, detail="User not found")

        mapped_skills = user_doc.get("mapped_skills", [])
        skills_vector = user_doc.get("skills_vector", {})
        top_skills = skills_vector.get("top_skills", [])

        # Extract skill labels
        skill_labels = []
        for ms in mapped_skills:
            label = ms.get("mapped_entity", {}).get("label")
            if label:
                skill_labels.append(label)
        for ts in top_skills:
            label = ts.get("preferredLabel") or ts.get("skill_name")
            if label:
                skill_labels.append(label)

        return {
            "success": True,
            "user": {
                "id": str(user_doc["_id"]),
                "email": user_doc.get("email", ""),
                "full_name": user_doc.get("full_name", "N/A"),
                "role": user_doc.get("role", "unknown"),
                "phone": user_doc.get("phone"),
                "city": user_doc.get("city"),
                "province": user_doc.get("province"),
                "skill_labels": list(set(skill_labels)),
                "skills_count": len(skill_labels),
                "has_preferences": user_doc.get("preference_vector") is not None,
                "preference_vector": user_doc.get("preference_vector"),
                "created_at": user_doc.get("created_at", "").isoformat() if user_doc.get("created_at") else None,
                "updated_at": user_doc.get("updated_at", "").isoformat() if user_doc.get("updated_at") else None,
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching user detail: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch user: {str(e)}"
        )


@router.put("/users/{user_id}/role")
async def update_user_role(
    user_id: str,
    role_update: Dict[str, str],
    current_user: dict = Depends(admin_user),
) -> Dict[str, Any]:
    """
    Change a user's role. Admin only.
    """
    users_collection = get_collection("users")
    new_role = role_update.get("role")

    valid_roles = ["seeker", "provider", "policy_maker", "admin"]
    if new_role not in valid_roles:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role. Must be one of: {valid_roles}"
        )

    try:
        result = await users_collection.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": {"role": new_role, "updated_at": datetime.now(timezone.utc)}}
        )

        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="User not found")

        info_log(f"Admin {current_user.get('email')} changed user {user_id} role to {new_role}", logger)

        return {"success": True, "message": f"Role updated to {new_role}"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user role: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update role: {str(e)}"
        )


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: str,
    current_user: dict = Depends(admin_user),
) -> Dict[str, Any]:
    """
    Delete a user. Admin only. Cannot delete yourself.
    """
    users_collection = get_collection("users")
    admin_id = current_user.get("sub")

    if user_id == admin_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own account"
        )

    try:
        result = await users_collection.delete_one({"_id": ObjectId(user_id)})

        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="User not found")

        info_log(f"Admin {current_user.get('email')} deleted user {user_id}", logger)

        return {"success": True, "message": "User deleted"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting user: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete user: {str(e)}"
        )


# ──────────────────────────────────────────────
# JOB MANAGEMENT
# ──────────────────────────────────────────────

@router.get("/jobs")
async def list_jobs(
    current_user: dict = Depends(admin_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    search: Optional[str] = Query(None),
    location: Optional[str] = Query(None),
) -> Dict[str, Any]:
    """
    List all jobs with pagination and search.
    """
    jobs_collection = get_collection("jobs")

    try:
        query = {}

        if search:
            query["opportunity_title"] = {"$regex": search, "$options": "i"}

        if location and location != "all":
            query["location"] = location

        total = await jobs_collection.count_documents(query)

        cursor = jobs_collection.find(query).sort("opportunity_title", 1).skip(skip).limit(limit)
        jobs = []
        async for job_doc in cursor:
            jobs.append({
                "id": str(job_doc["_id"]),
                "uuid": job_doc.get("uuid"),
                "opportunity_title": job_doc.get("opportunity_title", ""),
                "location": job_doc.get("location"),
                "city": job_doc.get("city"),
                "province": job_doc.get("province"),
                "contract_type": job_doc.get("contract_type"),
                "essential_skills": job_doc.get("essential_skills", []),
                "optional_skills": job_doc.get("optional_skills", []),
                "job_url": job_doc.get("job_url", ""),
                "attributes": job_doc.get("attributes", {}),
                "created_at": job_doc.get("created_at", "").isoformat() if job_doc.get("created_at") else None,
            })

        return {
            "success": True,
            "jobs": jobs,
            "total": total,
            "skip": skip,
            "limit": limit,
        }

    except Exception as e:
        logger.error(f"Error listing jobs: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list jobs: {str(e)}"
        )


@router.delete("/jobs/{job_id}")
async def delete_job(
    job_id: str,
    current_user: dict = Depends(admin_user),
) -> Dict[str, Any]:
    """
    Delete a job by its MongoDB _id.
    """
    jobs_collection = get_collection("jobs")

    try:
        result = await jobs_collection.delete_one({"_id": ObjectId(job_id)})

        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Job not found")

        info_log(f"Admin {current_user.get('email')} deleted job {job_id}", logger)

        return {"success": True, "message": "Job deleted"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting job: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete job: {str(e)}"
        )
