from datetime import datetime
from sqlalchemy import Column, Integer, String, BigInteger, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from backend.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(20), default="user") # 'admin', 'user'
    storage_quota_bytes = Column(BigInteger, default=1073741824) # 1 GB
    storage_used_bytes = Column(BigInteger, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    files = relationship("FileItem", back_populates="owner", cascade="all, delete-orphan")
    folders = relationship("Folder", back_populates="owner", cascade="all, delete-orphan")
    share_links = relationship("ShareLink", back_populates="creator", cascade="all, delete-orphan")


class Folder(Base):
    __tablename__ = "folders"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    parent_id = Column(Integer, ForeignKey("folders.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="folders")
    files = relationship("FileItem", back_populates="folder")
    subfolders = relationship("Folder", back_populates="parent_folder", remote_side=[id])
    parent_folder = relationship("Folder", back_populates="subfolders", remote_side=[parent_id])


class FileItem(Base):
    __tablename__ = "files"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False) # Original file name
    stored_name = Column(String(255), unique=True, nullable=False) # Unique storage key/filename
    storage_path = Column(Text, nullable=False) # S3 URI or local relative path
    mime_type = Column(String(100), default="application/octet-stream")
    file_size = Column(BigInteger, nullable=False) # Size in bytes
    category = Column(String(50), default="other") # image, document, video, audio, archive, code, other
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    folder_id = Column(Integer, ForeignKey("folders.id", ondelete="SET NULL"), nullable=True)
    
    is_public = Column(Boolean, default=False)
    is_starred = Column(Boolean, default=False)
    is_trashed = Column(Boolean, default=False)
    
    checksum = Column(String(64), nullable=True) # SHA-256
    download_count = Column(Integer, default=0)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("User", back_populates="files")
    folder = relationship("Folder", back_populates="files")
    share_links = relationship("ShareLink", back_populates="file", cascade="all, delete-orphan")


class ShareLink(Base):
    __tablename__ = "share_links"

    id = Column(Integer, primary_key=True, index=True)
    share_token = Column(String(64), unique=True, index=True, nullable=False)
    file_id = Column(Integer, ForeignKey("files.id", ondelete="CASCADE"), nullable=False)
    creator_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    
    password_hash = Column(String(255), nullable=True) # Optional password protection
    expires_at = Column(DateTime, nullable=True) # Optional expiration timestamp
    max_downloads = Column(Integer, default=-1) # -1 = unlimited
    current_downloads = Column(Integer, default=0)
    
    created_at = Column(DateTime, default=datetime.utcnow)

    file = relationship("FileItem", back_populates="share_links")
    creator = relationship("User", back_populates="share_links")
