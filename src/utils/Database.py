import os
from typing import Optional
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()


class DatabaseConnection:
    """PostgreSQL database connection manager"""
    
    _instance: Optional["DatabaseConnection"] = None
    _connection = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def connect(self):
        """Establish PostgreSQL database connection"""
        if self._connection is None or self._connection.closed:
            try:
                self._connection = psycopg2.connect(
                    host=os.getenv("POSTGRES_HOST", "localhost"),
                    port=int(os.getenv("POSTGRES_PORT", "5432")),
                    database=os.getenv("POSTGRES_DB", "microhack"),
                    user=os.getenv("POSTGRES_USER", "postgres"),
                    password=os.getenv("POSTGRES_PASSWORD", ""),
                    cursor_factory=RealDictCursor
                )
                self._connection.autocommit = True
                print("✅ PostgreSQL connection established")
            except psycopg2.Error as e:
                print(f"❌ PostgreSQL connection failed: {e}")
                raise
        return self._connection
    
    def get_cursor(self):
        """Get a database cursor"""
        conn = self.connect()
        return conn.cursor()
    
    def close(self):
        """Close database connection"""
        if self._connection and not self._connection.closed:
            self._connection.close()
            self._connection = None
            print("🔒 PostgreSQL connection closed")


def get_db() -> DatabaseConnection:
    """Get database instance"""
    return DatabaseConnection()
    
    def get_cursor(self):
        """Get a database cursor"""
        conn = self.connect()
        return conn.cursor()
    
    def close(self):
        """Close database connection"""
        if self._connection and not self._connection.closed:
            self._connection.close()
            self._connection = None


def get_db() -> DatabaseConnection:
    """Get database instance"""
    return DatabaseConnection()