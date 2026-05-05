"""
Centralized logging utility with DEBUG mode control.
Only prints logs to terminal when DEBUG=True in config.
"""
import logging
import sys
from app.core.config import settings

# Suppress MongoDB/Motor logs
logging.getLogger('motor').setLevel(logging.WARNING)
logging.getLogger('motor.motor_asyncio').setLevel(logging.WARNING)
logging.getLogger('pymongo').setLevel(logging.WARNING)
logging.getLogger('pymongo.connection').setLevel(logging.WARNING)
logging.getLogger('pymongo.serverSelection').setLevel(logging.WARNING)
logging.getLogger('pymongo.topology').setLevel(logging.WARNING)
logging.getLogger('pymongo.pool').setLevel(logging.WARNING)

# Suppress HTTP client logs (httpx, httpcore)
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('httpcore').setLevel(logging.WARNING)
logging.getLogger('httpcore.connection').setLevel(logging.WARNING)
logging.getLogger('httpcore.http11').setLevel(logging.WARNING)

# Configure root logger
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.WARNING,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance with DEBUG mode control.
    
    Args:
        name: Logger name (usually __name__)
    
    Returns:
        Logger instance
    """
    logger = logging.getLogger(name)
    
    # Set level based on DEBUG setting
    if settings.DEBUG:
        logger.setLevel(logging.DEBUG)
    else:
        logger.setLevel(logging.WARNING)
    
    return logger


def debug_log(message: str, logger: logging.Logger = None):
    """
    Print debug message only if DEBUG=True.
    
    Args:
        message: Message to log
        logger: Optional logger instance, uses print if None
    """
    if settings.DEBUG:
        if logger:
            logger.debug(message)
        else:
            print(f"[DEBUG] {message}")


def info_log(message: str, logger: logging.Logger = None):
    """
    Print info message only if DEBUG=True.
    
    Args:
        message: Message to log
        logger: Optional logger instance, uses print if None
    """
    if settings.DEBUG:
        if logger:
            logger.info(message)
        else:
            print(f"[INFO] {message}")
