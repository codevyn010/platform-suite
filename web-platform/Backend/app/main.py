"""
Main application entry point for the platform API
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Import logger early to suppress MongoDB logs before any DB operations
from app.core import logger  # noqa: F401

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import init_db, close_db, check_db_health, get_collection
from app.api.routes import auth, seekers, admin


async def seed_default_admin():
    """Create a default admin user on startup if one doesn't exist. Credentials from .env."""
    from datetime import datetime, timezone
    users = get_collection("users")
    admin_email = settings.ADMIN_SEED_EMAIL
    existing = await users.find_one({"email": admin_email})
    if not existing:
        now = datetime.now(timezone.utc)
        await users.insert_one({
            "email": admin_email,
            "full_name": "Platform Admin",
            "phone": None,
            "role": "admin",
            "hashed_password": hash_password(settings.ADMIN_SEED_PASSWORD),
            "city": None,
            "province": None,
            "created_at": now,
            "updated_at": now,
        })
        print(f" Default admin user created: {admin_email}")
    elif existing.get("role") != "admin":
        await users.update_one(
            {"_id": existing["_id"]},
            {"$set": {"role": "admin"}}
        )
        print(f" Promoted existing {admin_email} to admin role")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    await seed_default_admin()
    yield
    # Shutdown
    await close_db()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix=f"{settings.API_V1_PREFIX}/auth", tags=["authentication"])
app.include_router(seekers.router, prefix=f"{settings.API_V1_PREFIX}/seekers", tags=["seekers"])
app.include_router(admin.router, prefix=f"{settings.API_V1_PREFIX}/admin", tags=["admin"])

@app.get("/")
async def root():
    return {"message": "Welcome to the Opportunity Platform API", "version": "1.0.0"}

@app.get("/health")
async def health_check():
    """
    Health check endpoint that verifies both API and database connectivity.
    """
    db_healthy = await check_db_health()
    
    if db_healthy:
        return {
            "status": "healthy",
            "database": "connected"
        }
    else:
        return {
            "status": "unhealthy",
            "database": "disconnected"
        }
