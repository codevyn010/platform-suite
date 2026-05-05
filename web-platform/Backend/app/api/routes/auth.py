"""
Authentication routes for user registration and login.
No email verification required - accepts any valid email format for development.
"""
from fastapi import APIRouter, HTTPException, status, Depends
from datetime import datetime, timezone
from bson import ObjectId

from app.api.deps import get_current_user
from app.models.user import UserCreate, UserLogin, UserResponse, TokenResponse
from app.core.security import hash_password, verify_password, create_access_token
from app.db.session import get_collection

router = APIRouter()


def _user_to_dict(user_doc: dict) -> dict:
    """
    Convert MongoDB user document to response format.
    
    Args:
        user_doc: MongoDB document with _id
        
    Returns:
        dict: User data in response format
    """
    return {
        "id": str(user_doc["_id"]),
        "email": user_doc["email"],
        "full_name": user_doc["full_name"],
        "phone": user_doc.get("phone"),
        "role": user_doc["role"],
        "created_at": user_doc["created_at"],
        "updated_at": user_doc["updated_at"],
    }


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserCreate):
    """
    Register a new user with email and password.
    Email format is validated but no verification email is sent.
    
    Args:
        user_data: User registration data (email, password, role, etc.)
        
    Returns:
        TokenResponse: JWT token and user information
        
    Raises:
        HTTPException: If email already exists or validation fails
    """
    users_collection = get_collection("users")
    
    # Check if user with email already exists
    existing_user = await users_collection.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Hash password
    hashed_password = hash_password(user_data.password)
    
    # Create user document
    now = datetime.now(timezone.utc)
    user_doc = {
        "email": user_data.email,
        "full_name": user_data.full_name,
        "phone": user_data.phone,
        "role": user_data.role,
        "city": user_data.city,
        "province": user_data.province,
        "hashed_password": hashed_password,
        "created_at": now,
        "updated_at": now,
    }
    
    # Insert user into database
    result = await users_collection.insert_one(user_doc)
    user_doc["_id"] = result.inserted_id
    
    # Create JWT token
    token_data = {
        "sub": str(user_doc["_id"]),
        "email": user_doc["email"],
        "role": user_doc["role"],
    }
    access_token = create_access_token(data=token_data)
    
    # Return token and user info
    user_response = UserResponse(**_user_to_dict(user_doc))
    return TokenResponse(access_token=access_token, user=user_response)


@router.post("/login", response_model=TokenResponse)
async def login(credentials: UserLogin):
    """
    Login user with email and password.
    Returns JWT token on successful authentication.
    
    Args:
        credentials: User login credentials (email, password)
        
    Returns:
        TokenResponse: JWT token and user information
        
    Raises:
        HTTPException: If email/password is invalid
    """
    users_collection = get_collection("users")
    
    # Find user by email
    user_doc = await users_collection.find_one({"email": credentials.email})
    if not user_doc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    # Verify password
    if not verify_password(credentials.password, user_doc["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    # Create JWT token
    token_data = {
        "sub": str(user_doc["_id"]),
        "email": user_doc["email"],
        "role": user_doc["role"],
    }
    access_token = create_access_token(data=token_data)
    
    # Return token and user info
    user_response = UserResponse(**_user_to_dict(user_doc))
    return TokenResponse(access_token=access_token, user=user_response)


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(current_user: dict = Depends(get_current_user)):
    """
    Get current authenticated user information.
    
    Args:
        current_user: Current user from JWT token (injected by dependency)
        
    Returns:
        UserResponse: Current user information
    """
    users_collection = get_collection("users")
    user_id = current_user.get("sub")
    
    # Fetch user from database
    user_doc = await users_collection.find_one({"_id": ObjectId(user_id)})
    if not user_doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return UserResponse(**_user_to_dict(user_doc))
