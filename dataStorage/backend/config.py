import os
try:
    from pydantic_settings import BaseSettings
    from pydantic import ConfigDict
    
    class Settings(BaseSettings):
        HOST: str = "127.0.0.1"
        PORT: int = 8000
        SECRET_KEY: str = "super-secret-key-change-in-production-datastorage-2026"
        
        # Database URL: Primary MySQL, fallback to SQLite
        DATABASE_URL: str = "mysql+pymysql://root:password@localhost:3306/datastorage_db"
        SQLITE_FALLBACK_URL: str = "sqlite:///./datastorage.db"
        
        # AWS S3 Cloud Storage
        AWS_ACCESS_KEY_ID: str = ""
        AWS_SECRET_ACCESS_KEY: str = ""
        AWS_REGION: str = "us-east-1"
        AWS_BUCKET_NAME: str = ""
        AWS_ENDPOINT_URL: str = ""
        
        # Storage Fallback Directory
        LOCAL_STORAGE_DIR: str = "./cloud_storage"
        
        # Limits & Security
        JWT_ALGORITHM: str = "HS256"
        ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440 # 24 hours
        MAX_FILE_SIZE_MB: int = 100
        DEFAULT_STORAGE_QUOTA_MB: int = 1024 # 1 GB
        
        model_config = ConfigDict(
            env_file=".env",
            env_file_encoding="utf-8",
            extra="ignore"
        )

except ImportError:
    # Resilient fallback if pydantic-settings is missing
    try:
        from pydantic import BaseSettings
    except ImportError:
        class BaseSettings:
            pass

    class Settings:
        HOST: str = os.getenv("HOST", "127.0.0.1")
        PORT: int = int(os.getenv("PORT", "8000"))
        SECRET_KEY: str = os.getenv("SECRET_KEY", "super-secret-key-change-in-production-datastorage-2026")
        
        DATABASE_URL: str = os.getenv("DATABASE_URL", "mysql+pymysql://root:password@localhost:3306/datastorage_db")
        SQLITE_FALLBACK_URL: str = os.getenv("SQLITE_FALLBACK_URL", "sqlite:///./datastorage.db")
        
        AWS_ACCESS_KEY_ID: str = os.getenv("AWS_ACCESS_KEY_ID", "")
        AWS_SECRET_ACCESS_KEY: str = os.getenv("AWS_SECRET_ACCESS_KEY", "")
        AWS_REGION: str = os.getenv("AWS_REGION", "us-east-1")
        AWS_BUCKET_NAME: str = os.getenv("AWS_BUCKET_NAME", "")
        AWS_ENDPOINT_URL: str = os.getenv("AWS_ENDPOINT_URL", "")
        
        LOCAL_STORAGE_DIR: str = os.getenv("LOCAL_STORAGE_DIR", "./cloud_storage")
        
        JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
        ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))
        MAX_FILE_SIZE_MB: int = int(os.getenv("MAX_FILE_SIZE_MB", "100"))
        DEFAULT_STORAGE_QUOTA_MB: int = int(os.getenv("DEFAULT_STORAGE_QUOTA_MB", "1024"))

settings = Settings()

# Ensure local storage directory exists if using fallback
os.makedirs(settings.LOCAL_STORAGE_DIR, exist_ok=True)
