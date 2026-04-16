"""Database storage factory.

This module provides a factory pattern for creating storage instances
based on configuration. Supports SQLite, MySQL, and future database backends.
"""
import os
import logging
from typing import Optional

from .storage_base import BaseStorage


try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


def create_storage(
    db_type: Optional[str] = None,
    **kwargs
) -> BaseStorage:
    """Create a storage instance based on configuration.
    
    Args:
        db_type: Database type ('sqlite', 'mysql'). 
                 If None, reads from DB_TYPE env var (default: 'sqlite')
        **kwargs: Database-specific configuration parameters
        
    Returns:
        BaseStorage instance
        
    Raises:
        ValueError: If db_type is unsupported
        ImportError: If required database driver is not installed
        
    Environment Variables:
        DB_TYPE: Database type (sqlite|mysql)
        
        For SQLite:
            DB_PATH: Path to SQLite database file
            
        For MySQL:
            MYSQL_HOST: Database host
            MYSQL_PORT: Database port
            MYSQL_USER: Database user
            MYSQL_PASSWORD: Database password
            MYSQL_DATABASE: Database name
            MYSQL_POOL_SIZE: Connection pool size
            
    Examples:
        # Use default (SQLite from config)
        storage = create_storage()
        
        # Explicit SQLite
        storage = create_storage('sqlite', db_path='./data/posts.db')
        
        # MySQL
        storage = create_storage(
            'mysql',
            host='localhost',
            user='user',
            password='pass',
            database='linuxdo'
        )
    """
    # Determine database type
    if db_type is None:
        db_type = os.getenv('DB_TYPE', 'sqlite').lower()
    
    db_type = db_type.lower()
    
    # Create storage instance based on type
    if db_type == 'sqlite':
        from .storage_sqlite import SQLiteStorage
        storage = SQLiteStorage(**kwargs)
        log.info("Created SQLiteStorage instance")
        return storage
        
    elif db_type == 'mysql':
        from .storage_mysql import MySQLStorage
        storage = MySQLStorage(**kwargs)
        log.info("Created MySQLStorage instance")
        return storage
        
    else:
        raise ValueError(
            f"Unsupported database type: {db_type}. "
            f"Supported types: sqlite, mysql"
        )


def get_storage() -> BaseStorage:
    """Get or create the global storage instance.
    
    This is a singleton pattern - returns the same instance on subsequent calls.
    Configuration is read from environment variables.
    
    Returns:
        BaseStorage instance
    """
    global _storage_instance
    
    if _storage_instance is None:
        _storage_instance = create_storage()
    
    return _storage_instance


# Global storage instance (singleton)
_storage_instance: Optional[BaseStorage] = None


def reset_storage() -> None:
    """Reset the global storage instance.
    
    Useful for testing or when switching database configurations.
    Closes the existing instance before resetting.
    """
    global _storage_instance
    
    if _storage_instance is not None:
        try:
            _storage_instance.close()
        except Exception as e:
            log.warning(f"Error closing storage instance: {e}")
        
        _storage_instance = None
        log.info("Storage instance reset")
