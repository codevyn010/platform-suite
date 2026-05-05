"""
Routes for seekers (job seekers/users)
"""
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from typing import Dict, Any

from app.api.deps import get_current_user
from app.models.user_profile import UserProfileUpdate, UserProfileResponse
from app.services.cv_parsing import CVParsingService
from app.services.ner_service import NERService
from app.services.nel_service import NELService
from app.services.matching_service import MatchingService
from app.db.service_responses import create_service_response, update_service_response
from app.models.service_response import ServiceResponseCreate, ServiceResponseUpdate
from app.core.logger import get_logger, info_log, debug_log
from app.core.config import settings
from app.db.session import get_collection
from bson import ObjectId
from datetime import datetime, timezone

router = APIRouter()
logger = get_logger(__name__)


def _build_profile_response(user_doc: dict) -> UserProfileResponse:
    """Build a UserProfileResponse from a MongoDB user document."""
    mapped_skills = user_doc.get("mapped_skills", [])
    top_skills = user_doc.get("skills_vector", {}).get("top_skills", [])

    mapped_skill_labels = []
    for s in mapped_skills:
        label = None
        if isinstance(s, dict):
            label = s.get("mapped_entity", {}).get("label") or s.get("original_skill")
        elif isinstance(s, str):
            label = s
        if label:
            mapped_skill_labels.append(label)

    top_skill_labels = [
        s.get("preferredLabel", "")
        for s in top_skills
        if isinstance(s, dict) and s.get("preferredLabel")
    ]

    return UserProfileResponse(
        city=user_doc.get("city"),
        province=user_doc.get("province"),
        preference_vector=user_doc.get("preference_vector"),
        skill_groups_origin_uuids=user_doc.get("skill_groups_origin_uuids", []),
        has_mapped_skills=len(mapped_skills) > 0,
        mapped_skills_count=len(mapped_skills),
        has_skills_vector=len(top_skills) > 0,
        skills_vector_count=len(top_skills),
        mapped_skill_labels=mapped_skill_labels,
        top_skill_labels=top_skill_labels,
    )


@router.get("/recommendations")
async def get_recommendations(
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get job recommendations for the current authenticated user.
    Uses the matching API to find best matching jobs based on user's skills and preferences.

    Args:
        current_user: Authenticated user from JWT token

    Returns:
        Job recommendations with scores and breakdowns
    """
    # Extract user_id from JWT token
    user_id = current_user.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user token"
        )

    users_collection = get_collection("users")
    jobs_collection = get_collection("jobs")

    try:
        # Fetch user document
        user_doc = await users_collection.find_one({"_id": ObjectId(user_id)})
        if not user_doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        # Check for mapped skills first (from CV upload + NEL)
        mapped_skills = user_doc.get("mapped_skills", [])
        
        # If no mapped skills, check if user has skills_vector from supply data
        skills_vector = user_doc.get("skills_vector", {})
        top_skills_from_supply = skills_vector.get("top_skills", [])
        
        top_skills = []
        
        if mapped_skills:
            # Use ESCO mapped skills (preferred - from CV upload)
            info_log(f"Using {len(mapped_skills)} mapped skills from CV", logger)
            for mapped_skill in mapped_skills:
                mapped_entity = mapped_skill.get("mapped_entity", {})
                esco_uri = mapped_entity.get("uri", "")
                esco_label = mapped_entity.get("label", "")
                similarity_score = mapped_skill.get("similarity_score", 0.0)

                # Extract originUUID from ESCO URI (last part after last '/')
                # Example: http://data.europa.eu/esco/skill/ae6c77e4-7e67-4919-ad9a-8c041899bf1e
                origin_uuid = esco_uri.split("/")[-1] if esco_uri else None

                if origin_uuid and esco_label:
                    top_skills.append({
                        "preferredLabel": esco_label,
                        "originUUID": origin_uuid,
                        "proficiency": float(similarity_score) if similarity_score else 0.0
                    })
        elif top_skills_from_supply:
            # Use skills from supply data (for testing/dummy users)
            info_log(f"Using {len(top_skills_from_supply)} skills from supply data", logger)
            top_skills = top_skills_from_supply  # Already in correct format
        else:
            # No skills available at all
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No skills found. Please upload and process your CV first, or ensure your profile has skills data."
            )

        if not top_skills:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not extract valid skills. Please try uploading your CV again."
            )
        
        info_log(f"Getting recommendations for user {user_id} with {len(top_skills)} skills", logger)

        # Get user location and preferences (with sensible defaults)
        city = user_doc.get("city") or "Nairobi"
        province = user_doc.get("province") or "Nairobi"
        
        # Get preference_vector from user doc (with sensible defaults if not available)
        preference_vector = user_doc.get("preference_vector")
        if not preference_vector:
            # Default preferences (moderate values)
            preference_vector = {
                "earnings_per_month": 0.7,
                "task_content": 0.7,
                "physical_demand": 0.5,
                "work_flexibility": 0.7,
                "social_interaction": 0.5,
                "career_growth": 0.7,
                "social_meaning": 0.5
            }
            info_log(f"Using default preferences for user {user_id}", logger)

        # Get skill_groups_origin_uuids (if available, otherwise extract from skills)
        skill_groups_origin_uuids = user_doc.get("skill_groups_origin_uuids", [])
        
        # If no skill_groups but we have skills, try to extract from skills
        if not skill_groups_origin_uuids and top_skills:
            # Extract unique skill group UUIDs from skills (if they have skill_groups_origin_uuids field)
            # For now, leave empty - matching API can work without it
            debug_log(f"No skill_groups_origin_uuids found, proceeding without them", logger)

        # Build user profile for matching API
        user_profile = {
            "youth_id": str(user_id),
            "city": city,
            "province": province,
            "skills_vector": {
                "top_skills": top_skills
            },
            "skill_groups_origin_uuids": skill_groups_origin_uuids,
            "preference_vector": preference_vector
        }

        # Fetch all available jobs from database
        jobs_cursor = jobs_collection.find({})
        available_jobs = []
        async for job in jobs_cursor:
            # Convert MongoDB document to dict and remove _id
            job_dict = dict(job)
            job_dict.pop("_id", None)
            job_dict.pop("created_at", None)
            job_dict.pop("updated_at", None)
            available_jobs.append(job_dict)

        if not available_jobs:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No jobs available in the database"
            )

        info_log(f"Found {len(available_jobs)} jobs to match against", logger)

        # Build a lookup of job data by uuid for enrichment
        jobs_lookup = {job.get("uuid"): job for job in available_jobs if job.get("uuid")}

        # Call matching service
        matching_service = MatchingService()
        recommendations_response = await matching_service.get_recommendations(
            user_profile=user_profile,
            available_jobs=available_jobs
        )

        # Enrich each recommendation with job details from database
        enriched_recs = []
        for rec in recommendations_response.get("opportunity_recommendations", []):
            job_uuid = rec.get("uuid")
            job_data = jobs_lookup.get(job_uuid, {})

            # Merge essential_skills, optional_skills, job_url from job data
            if not rec.get("essential_skills"):
                rec["essential_skills"] = job_data.get("essential_skills", [])
            if not rec.get("optional_skills"):
                rec["optional_skills"] = job_data.get("optional_skills", [])
            if not rec.get("job_url"):
                rec["job_url"] = job_data.get("job_url", "")

            # Always derive matched/gap labels from user skills vs job skills
            if rec.get("essential_skills"):
                user_skill_labels = set()
                for s in top_skills:
                    label = s.get("preferredLabel", "") or s.get("skill_name", "")
                    if label:
                        user_skill_labels.add(label.lower())

                rec["essential_matched"] = [s for s in rec["essential_skills"] if s.lower() in user_skill_labels]
                rec["optional_matched"] = [s for s in rec.get("optional_skills", []) if s.lower() in user_skill_labels]
                rec["gaps_missing"] = [s for s in rec["essential_skills"] if s.lower() not in user_skill_labels]

            enriched_recs.append(rec)

        # Return recommendations
        return {
            "success": True,
            "user_id": str(user_id),
            "recommendations_count": len(enriched_recs),
            "opportunity_recommendations": enriched_recs
        }

    except HTTPException:
        raise
    except Exception as e:
        error_msg = f"Error getting recommendations for user {user_id}: {str(e)}"
        logger.error(error_msg)
        debug_log(error_msg, logger)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred while getting recommendations: {str(e)}"
        )


@router.get("/profile", response_model=UserProfileResponse)
async def get_user_profile(
    current_user: dict = Depends(get_current_user)
) -> UserProfileResponse:
    """
    Get current user's profile information (location, preferences, skills status).
    
    Args:
        current_user: Authenticated user from JWT token
        
    Returns:
        UserProfileResponse: User profile data
    """
    user_id = current_user.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user token"
        )
    
    users_collection = get_collection("users")
    
    try:
        user_doc = await users_collection.find_one({"_id": ObjectId(user_id)})
        if not user_doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        return _build_profile_response(user_doc)
    
    except HTTPException:
        raise
    except Exception as e:
        error_msg = f"Error getting user profile: {str(e)}"
        logger.error(error_msg)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error_msg
        )


@router.put("/profile", response_model=UserProfileResponse)
async def update_user_profile(
    profile_update: UserProfileUpdate,
    current_user: dict = Depends(get_current_user)
) -> UserProfileResponse:
    """
    Update user profile information (location, preferences, etc.).
    This information is required for job recommendations.
    
    Args:
        profile_update: Profile data to update
        current_user: Authenticated user from JWT token
        
    Returns:
        UserProfileResponse: Updated user profile data
    """
    user_id = current_user.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user token"
        )
    
    users_collection = get_collection("users")
    
    try:
        # Build update data
        update_data = {"updated_at": datetime.now(timezone.utc)}
        
        if profile_update.city is not None:
            update_data["city"] = profile_update.city
        if profile_update.province is not None:
            update_data["province"] = profile_update.province
        if profile_update.preference_vector is not None:
            update_data["preference_vector"] = profile_update.preference_vector.dict()
        if profile_update.skill_groups_origin_uuids is not None:
            update_data["skill_groups_origin_uuids"] = profile_update.skill_groups_origin_uuids
        
        # Update user document
        result = await users_collection.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": update_data}
        )
        
        if result.matched_count == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        info_log(f"Updated profile for user {user_id}", logger)
        
        user_doc = await users_collection.find_one({"_id": ObjectId(user_id)})
        return _build_profile_response(user_doc)
    
    except HTTPException:
        raise
    except Exception as e:
        error_msg = f"Error updating user profile: {str(e)}"
        logger.error(error_msg)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error_msg
        )


@router.post("/upload-cv")
async def upload_cv(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    """
    Upload and parse CV file using external CV parsing service.
    Saves the service response to service_responses collection.
    
    Args:
        file: CV file (PDF, DOC, DOCX)
        current_user: Authenticated user from JWT token
    
    Returns:
        Success message with parsed CV data
    """
    # Extract user_id from JWT token (stored as "sub" in JWT payload)
    user_id = current_user.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user token"
        )
    user_id = str(user_id)
    info_log(f"📤 CV upload request from user {user_id}: {file.filename}", logger)
    
    # Validate file type
    allowed_extensions = {'.pdf', '.doc', '.docx'}
    file_extension = '.' + file.filename.split('.')[-1].lower() if '.' in file.filename else ''
    
    if file_extension not in allowed_extensions:
        debug_log(f"   Invalid file type: {file_extension}", logger)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file type. Allowed: {', '.join(allowed_extensions)}"
        )
    
    # Validate file size (max 10MB)
    file_content = await file.read()
    file_size_mb = len(file_content) / (1024 * 1024)
    debug_log(f"   File size: {file_size_mb:.2f} MB", logger)
    
    if file_size_mb > 10:
        debug_log(f"   File too large: {file_size_mb:.2f} MB", logger)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File size exceeds 10MB limit"
        )
    
    # Create initial service response record with "pending" status
    service_response = ServiceResponseCreate(
        user_id=user_id,
        service_name="cv_parsing",
        service_version="v1",
        service_endpoint="http://localhost:8001/extract",
        request_data={
            "filename": file.filename,
            "file_size": len(file_content),
            "file_size_mb": round(file_size_mb, 2),
            "content_type": file.content_type
        },
        status="pending"
    )
    
    try:
        # Save pending record to database
        info_log(f"Saving pending service response to database...", logger)
        db_record = await create_service_response(service_response)
        debug_log(f"   Database record ID: {db_record.id}", logger)
        
        # Call CV parsing service
        info_log(f"Calling CV parsing service...", logger)
        cv_service = CVParsingService()
        parsed_data = await cv_service.extract_cv(file_content, file.filename)
        
        # Update service response record with success
        info_log(f"Updating database record with success...", logger)
        update_data = ServiceResponseUpdate(
            response_data=parsed_data,
            status="success"
        )
        await update_service_response(db_record.id, update_data)
        
        info_log(f"CV parsed successfully for user {user_id}, record: {db_record.id}", logger)
        
        # NER Integration - Extract skills from responsibilities
        skills_extracted = []
        ner_error = None
        mapped_skills = []
        nel_error = None
        
        try:
            # Extract responsibilities text from CV parsing response
            # Structure: data.experiences[].responsibilities.responsibilities[]
            responsibilities_list = []
            
            # Check if parsed_data has 'data' key (wrapped response)
            cv_data = parsed_data.get("data", parsed_data)
            
            # Extract from experiences array
            experiences = cv_data.get("experiences", [])
            if experiences:
                for exp in experiences:
                    exp_responsibilities = exp.get("responsibilities", {})
                    if isinstance(exp_responsibilities, dict):
                        # Structure: responsibilities.responsibilities[]
                        resp_list = exp_responsibilities.get("responsibilities", [])
                        if isinstance(resp_list, list):
                            responsibilities_list.extend(resp_list)
                    elif isinstance(exp_responsibilities, list):
                        # Direct list of responsibilities
                        responsibilities_list.extend(exp_responsibilities)
                    elif isinstance(exp_responsibilities, str):
                        # Single string
                        responsibilities_list.append(exp_responsibilities)
            
            # Also check for direct responsibilities field (fallback)
            if not responsibilities_list:
                direct_resp = cv_data.get("responsibilities", "")
                if direct_resp:
                    if isinstance(direct_resp, list):
                        responsibilities_list = direct_resp
                    else:
                        responsibilities_list = [direct_resp]
            
            # Combine all responsibilities into a single text string
            if isinstance(responsibilities_list, list):
                responsibilities_text = " ".join([str(r) for r in responsibilities_list if r])
            else:
                responsibilities_text = str(responsibilities_list) if responsibilities_list else ""
            
            if not responsibilities_text or not responsibilities_text.strip():
                debug_log(f"   Warning: No responsibilities found in CV parsing response", logger)
                debug_log(f"   Response structure: {list(cv_data.keys())}", logger)
                raise ValueError("No responsibilities found in CV parsing response")
            
            info_log(f"Extracting skills from responsibilities using NER service...", logger)
            debug_log(f"   Responsibilities text length: {len(responsibilities_text)} chars", logger)
            
            # Call NER service to extract skills
            ner_service = NERService()
            ner_response = await ner_service.extract_entities(
                text=responsibilities_text,
                entity_types=["skill"]
            )
            
            # Save NER service response to database
            ner_service_response = ServiceResponseCreate(
                user_id=user_id,
                service_name="ner_extraction",
                service_version="v1",
                service_endpoint=f"{settings.NER_SERVICE_URL}/v1/ner",
                request_data={
                    "text_length": len(responsibilities_text),
                    "entity_types": ["skill"]
                },
                response_data=ner_response,
                status="success"
            )
            ner_db_record = await create_service_response(ner_service_response)
            info_log(f"Saved NER service response: {ner_db_record.id}", logger)
            
            # Log NER response structure for debugging
            debug_log(f"   NER response type: {type(ner_response)}", logger)
            debug_log(f"   NER response keys: {list(ner_response.keys()) if isinstance(ner_response, dict) else 'N/A'}", logger)
            debug_log(f"   NER response sample: {str(ner_response)[:200]}...", logger)
            
            # Extract skills from NER response
            # Handle different possible response structures
            entities = ner_response.get("entities", [])
            if isinstance(entities, list) and len(entities) > 0:
                # Structure: {"entities": [{"entity_type": "skill", "surface_form": "Python", ...}, ...]}
                skills_extracted = []
                debug_log(f"   Processing {len(entities)} entities", logger)
                for entity in entities:
                    if isinstance(entity, dict):
                        # Check for entity_type (NER service format)
                        entity_type = entity.get("entity_type")
                        debug_log(f"   Entity type: {entity_type}, keys: {list(entity.keys())}", logger)
                        if entity_type == "skill":
                            # Use surface_form as the skill name
                            skill_text = entity.get("surface_form") or entity.get("text") or entity.get("skill")
                            debug_log(f"   Found skill: {skill_text}", logger)
                            if skill_text:
                                skills_extracted.append(skill_text)
                        # Fallback: check for type (alternative format)
                        elif entity.get("type") == "skill":
                            skill_text = entity.get("text") or entity.get("surface_form")
                            if skill_text:
                                skills_extracted.append(skill_text)
                    else:
                        # Direct string in list
                        skills_extracted.append(str(entity))
                
                debug_log(f"   Extracted {len(skills_extracted)} skills from entities", logger)
            elif isinstance(ner_response, dict) and "skills" in ner_response:
                # Structure: {"skills": ["Python", "scikit-learn", ...]}
                skills_extracted = ner_response["skills"]
            elif isinstance(ner_response, list):
                # Structure: ["Python", "scikit-learn", ...]
                skills_extracted = [str(skill) for skill in ner_response]
            else:
                debug_log(f"   Warning: Unexpected NER response structure: {type(ner_response)}", logger)
                skills_extracted = []
            
            # Remove duplicates and empty strings, normalize
            skills_extracted = list(set([
                skill.strip() 
                for skill in skills_extracted 
                if skill and skill.strip()
            ]))
            
            info_log(f"Extracted {len(skills_extracted)} skills: {skills_extracted[:5]}...", logger)
            
            # Update user document with extracted skills (with traceability)
            if skills_extracted:
                users_collection = get_collection("users")
                skill_records = [
                    {
                        "skill": skill,
                        "source": "cv_parsing",
                        "service_response_id": str(ner_db_record.id),
                        "extracted_at": datetime.utcnow()
                    }
                    for skill in skills_extracted
                ]
                
                debug_log(f"   Preparing to update user {user_id} with skills", logger)
                debug_log(f"   Skill records: {skill_records[:3]}...", logger)
                
                # Update user document - replace existing skills (or create new array)
                update_result = await users_collection.update_one(
                    {"_id": ObjectId(user_id)},
                    {
                        "$set": {
                            "skills_extracted": skill_records,
                            "updated_at": datetime.utcnow()
                        }
                    }
                )
                
                if update_result.matched_count > 0:
                    if update_result.modified_count > 0:
                        info_log(f"Updated user {user_id} with {len(skills_extracted)} skills", logger)
                    else:
                        debug_log(f"   User {user_id} found but no changes made (skills may be identical)", logger)
                else:
                    error_msg = f"Warning: User {user_id} not found in database - skills not saved"
                    logger.warning(error_msg)
                    debug_log(error_msg, logger)
                
                # NEL Integration - Link skills to ESCO taxonomy
                nel_db_record = None
                
                if skills_extracted:
                    try:
                        info_log(f"Linking {len(skills_extracted)} skills to ESCO taxonomy...", logger)
                        
                        # Convert skills to NEL input format
                        nel_entities = [
                            {
                                "text": skill,
                                "entity_type": "skill"
                            }
                            for skill in skills_extracted
                        ]
                        
                        nel_options = {
                            "top_k": 5,
                            "min_similarity": 0
                        }
                        
                        # Create pending NEL service response record
                        nel_service_response_create = ServiceResponseCreate(
                            user_id=user_id,
                            service_name="nel_linking",
                            service_version="v1",
                            service_endpoint=f"{settings.NEL_SERVICE_URL}/v1/nel",
                            request_data={
                                "entities_count": len(nel_entities),
                                "options": nel_options
                            },
                            status="pending"
                        )
                        nel_db_record = await create_service_response(nel_service_response_create)
                        info_log(f"Created pending NEL service response: {nel_db_record.id}", logger)
                        
                        # Call NEL service
                        nel_service = NELService()
                        nel_response = await nel_service.link_entities(
                            entities=nel_entities,
                            options=nel_options
                        )
                        
                        # Log NEL response structure for debugging
                        debug_log(f"   NEL response type: {type(nel_response)}", logger)
                        debug_log(f"   NEL response keys: {list(nel_response.keys()) if isinstance(nel_response, dict) else 'N/A'}", logger)
                        debug_log(f"   NEL response sample: {str(nel_response)[:300]}...", logger)
                        
                        # Update NEL service response with success
                        update_data_nel = ServiceResponseUpdate(
                            response_data=nel_response,
                            status="success"
                        )
                        await update_service_response(nel_db_record.id, update_data_nel)
                        info_log(f"Updated NEL service response {nel_db_record.id} with success.", logger)
                        
                        # Extract mapped entities from NEL response
                        # Structure: {"linked_entities": [{"input_text": "...", "entity_type": "skill", "matches": [...]}, ...]}
                        debug_log(f"   Full NEL response structure: {str(nel_response)[:500]}...", logger)
                        
                        # Extract linked_entities from response
                        linked_entities = nel_response.get("linked_entities", [])
                        
                        debug_log(f"   Extracted linked_entities type: {type(linked_entities)}, length: {len(linked_entities) if isinstance(linked_entities, list) else 'N/A'}", logger)
                        
                        if isinstance(linked_entities, list) and len(linked_entities) > 0:
                            debug_log(f"   First linked entity sample: {str(linked_entities[0])[:300]}...", logger)
                            
                            # Create a mapping dictionary for quick lookup by input_text
                            linked_entities_map = {}
                            for linked_entity in linked_entities:
                                if isinstance(linked_entity, dict):
                                    input_text = linked_entity.get("input_text")
                                    if input_text:
                                        linked_entities_map[input_text.lower()] = linked_entity
                            
                            debug_log(f"   Created lookup map with {len(linked_entities_map)} entries", logger)
                            
                            # Process each extracted skill
                            for skill in skills_extracted:
                                # Find corresponding linked entity by matching input_text
                                linked_entity = linked_entities_map.get(skill.lower())
                                
                                if not linked_entity:
                                    # Try exact match
                                    linked_entity = linked_entities_map.get(skill)
                                
                                if linked_entity and isinstance(linked_entity, dict):
                                    # Get matches array
                                    matches = linked_entity.get("matches", [])
                                    
                                    if isinstance(matches, list) and len(matches) > 0:
                                        # Take the first match (highest similarity, as they're usually sorted)
                                        best_match = matches[0]
                                        
                                        if isinstance(best_match, dict):
                                            # Extract match information
                                            similarity_score = best_match.get("similarity_score", 0.0)
                                            esco_label = best_match.get("label", "")
                                            esco_uri = best_match.get("uri", "")
                                            taxonomy = best_match.get("taxonomy", "esco")
                                            
                                            # Create mapped entity object with all ESCO information
                                            mapped_entity = {
                                                "label": esco_label,
                                                "uri": esco_uri,
                                                "taxonomy": taxonomy,
                                                "similarity_score": float(similarity_score) if similarity_score else 0.0
                                            }
                                            
                                            # Include all matches if available (for reference)
                                            if len(matches) > 1:
                                                mapped_entity["all_matches"] = matches[:5]  # Top 5 matches
                                            
                                            debug_log(f"   Creating mapped_skill_record for: {skill}, ESCO label: {esco_label}, similarity: {similarity_score}", logger)
                                            
                                            mapped_skill_record = {
                                                "original_skill": skill,
                                                "taxonomy_name": "ESCO",
                                                "mapped_entity": mapped_entity,  # Full entity object with ESCO info
                                                "similarity_score": float(similarity_score) if similarity_score else 0.0,
                                                "source": "cv_parsing",
                                                "service_response_id": str(nel_db_record.id),
                                                "mapped_at": datetime.utcnow()
                                            }
                                            mapped_skills.append(mapped_skill_record)
                                        else:
                                            debug_log(f"   Warning: Best match is not a dict for skill: {skill}", logger)
                                    else:
                                        debug_log(f"   Warning: No matches found in linked_entity for skill: {skill}", logger)
                                else:
                                    # No linked entity found for this skill
                                    debug_log(f"   Warning: No linked entity found for skill: {skill}", logger)
                        else:
                            debug_log(f"   Warning: linked_entities is not a list or is empty. Type: {type(linked_entities)}, Value: {linked_entities}", logger)
                        
                        info_log(f"Mapped {len(mapped_skills)} skills to ESCO taxonomy", logger)
                        
                        # Update user document with mapped skills
                        if mapped_skills:
                            update_result_mapped = await users_collection.update_one(
                                {"_id": ObjectId(user_id)},
                                {
                                    "$set": {
                                        "mapped_skills": mapped_skills,
                                        "updated_at": datetime.utcnow()
                                    }
                                }
                            )
                            
                            if update_result_mapped.matched_count > 0:
                                if update_result_mapped.modified_count > 0:
                                    info_log(f"Updated user {user_id} with {len(mapped_skills)} mapped skills", logger)
                                else:
                                    debug_log(f"   User {user_id} found but mapped skills unchanged", logger)
                            else:
                                error_msg = f"Warning: User {user_id} not found when updating mapped skills"
                                logger.warning(error_msg)
                                debug_log(error_msg, logger)
                    
                    except Exception as nel_e:
                        nel_error = str(nel_e)
                        error_msg = f"Warning: Skill linking to ESCO failed: {nel_error}"
                        logger.warning(error_msg)
                        debug_log(error_msg, logger)
                        
                        # Save NEL error to service_responses for traceability
                        if nel_db_record:
                            update_data_nel_error = ServiceResponseUpdate(
                                status="error",
                                error_message=nel_error
                            )
                            await update_service_response(nel_db_record.id, update_data_nel_error)
                            info_log(f"Updated NEL service response {nel_db_record.id} with error.", logger)
                        else:
                            # Create error record if no pending record was created
                            nel_service_response_error = ServiceResponseCreate(
                                user_id=user_id,
                                service_name="nel_linking",
                                service_version="v1",
                                service_endpoint=f"{settings.NEL_SERVICE_URL}/v1/nel",
                                request_data={
                                    "entities_count": len(skills_extracted) if skills_extracted else 0,
                                    "options": {"top_k": 5, "min_similarity": 0}
                                },
                                status="error",
                                error_message=nel_error
                            )
                            await create_service_response(nel_service_response_error)
                            info_log(f"Created NEL error record.", logger)
            
        except Exception as ner_e:
            ner_error = str(ner_e)
            error_msg = f"Warning: Skill extraction failed: {ner_error}"
            logger.warning(error_msg)
            debug_log(error_msg, logger)
            
            # Save NER error to service_responses for traceability
            try:
                ner_service_response = ServiceResponseCreate(
                    user_id=user_id,
                    service_name="ner_extraction",
                    service_version="v1",
                    service_endpoint=f"{settings.NER_SERVICE_URL}/v1/ner",
                    request_data={
                        "text_length": len(parsed_data.get("responsibilities", "")),
                        "entity_types": ["skill"]
                    },
                    status="error",
                    error_message=ner_error
                )
                await create_service_response(ner_service_response)
            except Exception as save_error:
                debug_log(f"   Warning: Failed to save NER error record: {save_error}", logger)
        
        # Return response (CV parsing always succeeds, NER is optional)
        response_data = {
            "success": True,
            "message": "CV parsed successfully",
            "data": parsed_data,
            "filename": file.filename,
            "service_response_id": db_record.id
        }
        
        if skills_extracted:
            response_data["skills_extracted"] = skills_extracted
            response_data["skills_count"] = len(skills_extracted)
        
        if mapped_skills:
            response_data["mapped_skills_count"] = len(mapped_skills)
            response_data["mapped_skills"] = [
                {
                    "original_skill": m["original_skill"],
                    "taxonomy_name": m["taxonomy_name"],
                    "similarity_score": m["similarity_score"],
                    "mapped_entity": m["mapped_entity"]  # Include full mapped_entity with label
                }
                for m in mapped_skills  # Return all mapped skills
            ]
        
        if ner_error:
            response_data["skill_extraction_error"] = "Skill extraction failed"
            response_data["skill_extraction_warning"] = ner_error
        
        if nel_error:
            response_data["skill_linking_error"] = "Skill linking to ESCO failed"
            response_data["skill_linking_warning"] = nel_error
        
        return response_data
        
    except Exception as e:
        # Update service response record with error
        if 'db_record' in locals():
            debug_log(f"   Updating database record with error...", logger)
            update_data = ServiceResponseUpdate(
                status="error",
                error_message=str(e)
            )
            await update_service_response(db_record.id, update_data)
        
        error_msg = f"Error parsing CV for user {user_id}: {str(e)}"
        logger.error(error_msg)
        debug_log(error_msg, logger)
        
        # Handle specific error types
        if "HTTPStatusError" in str(type(e)):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="CV parsing service returned an error"
            )
        elif "RequestError" in str(type(e)) or "ConnectError" in str(type(e)):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="CV parsing service is currently unavailable. Please make sure the service is running on port 8001."
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"An error occurred while parsing the CV: {str(e)}"
            )
