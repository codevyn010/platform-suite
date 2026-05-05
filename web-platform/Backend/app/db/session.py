"""
MongoDB connection logic and database session management using Motor async driver.
All functions follow functional programming patterns - pure functions with no side effects
except for connection lifecycle management.
"""
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase, AsyncIOMotorCollection
from typing import Optional

from app.core.config import settings
from app.core.logger import get_logger, info_log, debug_log

logger = get_logger(__name__)

# Global database client and database instance
client: Optional[AsyncIOMotorClient] = None
database: Optional[AsyncIOMotorDatabase] = None


def _create_motor_client() -> AsyncIOMotorClient:
    """
    Create a Motor async MongoDB client with optimized connection pool settings.
    Handles SSL/TLS for MongoDB Atlas connections.
    
    Returns:
        AsyncIOMotorClient: Configured MongoDB client instance
    """
    # Check if connection string is for MongoDB Atlas (mongodb+srv://)
    is_atlas = settings.MONGODB_URL.startswith('mongodb+srv://')
    
    # Base connection parameters
    client_params = {
        'maxPoolSize': settings.MONGODB_MAX_POOL_SIZE,
        'minPoolSize': settings.MONGODB_MIN_POOL_SIZE,
        'connectTimeoutMS': settings.MONGODB_CONNECT_TIMEOUT_MS,
        'serverSelectionTimeoutMS': settings.MONGODB_SERVER_SELECTION_TIMEOUT_MS,
        'retryWrites': True,
        'retryReads': True,
    }
    
    # For MongoDB Atlas, add TLS configuration
    # Note: tlsAllowInvalidCertificates=True is for development only
    # In production, use proper certificate validation
    if is_atlas:
        client_params['tls'] = True
        client_params['tlsAllowInvalidCertificates'] = True
    
    return AsyncIOMotorClient(settings.MONGODB_URL, **client_params)


async def init_db() -> None:
    """
    Initialize MongoDB connection and verify connectivity.
    Raises exception if connection fails to ensure application doesn't start with broken DB.
    
    Raises:
        Exception: If MongoDB connection or ping fails
    """
    global client, database
    
    try:
        client = _create_motor_client()
        database = client[settings.DATABASE_NAME]
        
        # Verify connection with ping command
        await client.admin.command('ping')
        
        info_log(f"✓ Successfully connected to MongoDB database: {settings.DATABASE_NAME}", logger)
        
    except Exception as e:
        error_msg = f"✗ Failed to connect to MongoDB: {str(e)}"
        logger.error(error_msg)
        if settings.DEBUG:
            print(error_msg)
        raise


async def close_db() -> None:
    """
    Gracefully close MongoDB connection and cleanup resources.
    Safe to call multiple times - checks if client exists before closing.
    """
    global client
    
    if client:
        client.close()
        info_log("✓ MongoDB connection closed", logger)


async def check_db_health() -> bool:
    """
    Check if MongoDB connection is healthy by pinging the server.
    
    Returns:
        bool: True if connection is healthy, False otherwise
    """
    global client
    
    if client is None:
        return False
    
    try:
        await client.admin.command('ping')
        return True
    except Exception as e:
        debug_log(f"MongoDB health check failed: {str(e)}", logger)
        return False


def get_database() -> AsyncIOMotorDatabase:
    """
    Get the MongoDB database instance.
    Pure function that returns the global database instance.
    
    Returns:
        AsyncIOMotorDatabase: MongoDB database instance
        
    Raises:
        RuntimeError: If database is not initialized
    """
    if database is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    return database


def create_standalone_client() -> AsyncIOMotorClient:
    """Create a standalone Motor client for use in scripts outside the app lifecycle."""
    return _create_motor_client()


def get_collection(collection_name: str) -> AsyncIOMotorCollection:
    """
    Get a MongoDB collection by name.
    Pure function that returns collection instance for the given name.
    
    Args:
        collection_name: Name of the collection to retrieve
        
    Returns:
        AsyncIOMotorCollection: MongoDB collection instance
        
    Raises:
        RuntimeError: If database is not initialized
    """
    db = get_database()
    return db[collection_name]
