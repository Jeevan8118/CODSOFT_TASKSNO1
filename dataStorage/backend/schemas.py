from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr, Field

# User Schemas
class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=6)

class UserLogin(BaseModel):
    username: str
    password: str

class UserOut(BaseModel):
    id: int
    username: str
    email: str
    role: str
    storage_quota_bytes: int
    storage_used_bytes: int
    created_at: datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

class TokenData(BaseModel):
    username: Optional[str] = None
    user_id: Optional[int] = None

# Folder Schemas
class FolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    parent_id: Optional[int] = None

class FolderOut(BaseModel):
    id: int
    name: str
    owner_id: int
    parent_id: Optional[int]
    created_at: datetime

    class Config:
        from_attributes = True

# File Schemas
class FileOut(BaseModel):
    id: int
    filename: str
    stored_name: str
    storage_path: str
    mime_type: str
    file_size: int
    category: str
    owner_id: int
    folder_id: Optional[int]
    is_public: bool
    is_starred: bool
    is_trashed: bool
    download_count: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class FileUpdate(BaseModel):
    filename: Optional[str] = None
    folder_id: Optional[int] = None
    is_public: Optional[bool] = None
    is_starred: Optional[bool] = None
    is_trashed: Optional[bool] = None

# Share Link Schemas
class ShareLinkCreate(BaseModel):
    file_id: int
    expires_in_hours: Optional[int] = None # None = never expires
    password: Optional[str] = None
    max_downloads: Optional[int] = -1 # -1 = unlimited

class ShareLinkOut(BaseModel):
    id: int
    share_token: str
    file_id: int
    file_name: str
    file_size: int
    mime_type: str
    category: str
    has_password: bool
    expires_at: Optional[datetime]
    max_downloads: int
    current_downloads: int
    created_at: datetime
    share_url: str

    class Config:
        from_attributes = True

class ShareAccessRequest(BaseModel):
    password: Optional[str] = None

# Storage Stats Schema
class CategoryStat(BaseModel):
    category: str
    count: int
    total_bytes: int

class StorageStatsOut(BaseModel):
    storage_used_bytes: int
    storage_quota_bytes: int
    usage_percentage: float
    total_files: int
    categories: List[CategoryStat]
