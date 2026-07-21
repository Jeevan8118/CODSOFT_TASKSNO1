import os
import uuid
from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Form, Query, Response
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.config import settings
from backend.database import engine, Base, get_db, DB_TYPE
from backend.models import User, FileItem, ShareLink, Folder
from backend.schemas import (
    UserCreate, UserLogin, UserOut, Token,
    FileOut, FileUpdate, ShareLinkCreate, ShareLinkOut,
    ShareAccessRequest, StorageStatsOut, CategoryStat,
    FolderCreate, FolderOut
)
from backend.auth import (
    hash_password, verify_password, create_access_token,
    get_current_user, get_optional_user
)
from backend.storage import storage_service

# Initialize DB Tables on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Cloud File Storage System API",
    description="Secure Python FastAPI backend for file management, AWS S3 / Local storage, user permissions, and shareable links.",
    version="1.0.0"
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- AUTH ROUTES ---

@app.post("/api/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register_user(user_in: UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(
        (User.username == user_in.username) | (User.email == user_in.email)
    ).first()
    if db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already registered."
        )
    
    hashed_pwd = hash_password(user_in.password)
    new_user = User(
        username=user_in.username,
        email=user_in.email,
        hashed_password=hashed_pwd,
        role="user",
        storage_quota_bytes=settings.DEFAULT_STORAGE_QUOTA_MB * 1024 * 1024,
        storage_used_bytes=0
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@app.post("/api/auth/login", response_model=Token)
def login_user(user_in: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == user_in.username).first()
    if not user or not verify_password(user_in.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password."
        )
    
    access_token = create_access_token(data={"sub": user.username, "id": user.id})
    return Token(access_token=access_token, token_type="bearer", user=UserOut.model_validate(user))

@app.get("/api/auth/me", response_model=UserOut)
def get_current_user_profile(current_user: User = Depends(get_current_user)):
    return current_user


# --- FILE MANAGEMENT ROUTES ---

@app.post("/api/files/upload", response_model=FileOut, status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = File(...),
    folder_id: Optional[int] = Form(None),
    is_public: bool = Form(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    content = await file.read()
    file_size = len(content)
    
    # 1. File size & extension validation
    storage_service.validate_file(file.filename, file_size)
    
    # 2. Check storage quota
    if current_user.storage_used_bytes + file_size > current_user.storage_quota_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Storage quota exceeded. Please delete unused files or upgrade quota."
        )

    # 3. Generate stored name & category
    file_ext = os.path.splitext(file.filename)[1]
    stored_name = f"{uuid.uuid4().hex}{file_ext}"
    category = storage_service.determine_category(file.filename, file.content_type or "")
    checksum = storage_service.calculate_checksum(content)

    # 4. Save file to Cloud Storage (S3) or Local fallback
    storage_path = storage_service.save_file(content, stored_name, file.content_type or "application/octet-stream")

    # 5. Database record creation
    db_file = FileItem(
        filename=file.filename,
        stored_name=stored_name,
        storage_path=storage_path,
        mime_type=file.content_type or "application/octet-stream",
        file_size=file_size,
        category=category,
        owner_id=current_user.id,
        folder_id=folder_id,
        is_public=is_public,
        checksum=checksum
    )
    db.add(db_file)
    
    # Update user storage used bytes
    current_user.storage_used_bytes += file_size
    db.commit()
    db.refresh(db_file)
    
    return db_file

@app.get("/api/files", response_model=List[FileOut])
def list_files(
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    starred: Optional[bool] = Query(None),
    trashed: Optional[bool] = Query(False),
    folder_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(FileItem).filter(FileItem.owner_id == current_user.id)
    
    if trashed is not None:
        query = query.filter(FileItem.is_trashed == trashed)
    if starred is True:
        query = query.filter(FileItem.is_starred == True)
    if category and category.lower() != "all":
        query = query.filter(FileItem.category == category.lower())
    if folder_id is not None:
        query = query.filter(FileItem.folder_id == folder_id)
    if search:
        search_pattern = f"%{search}%"
        query = query.filter(FileItem.filename.ilike(search_pattern))

    return query.order_by(FileItem.created_at.desc()).all()

@app.get("/api/files/{file_id}", response_model=FileOut)
def get_file_metadata(
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db_file = db.query(FileItem).filter(FileItem.id == file_id).first()
    if not db_file:
        raise HTTPException(status_code=404, detail="File not found.")
    if db_file.owner_id != current_user.id and current_user.role != "admin" and not db_file.is_public:
        raise HTTPException(status_code=403, detail="Access denied.")
    return db_file

@app.get("/api/files/{file_id}/stream")
def stream_file_content(
    file_id: int,
    token: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    current_user = None
    if token:
        try:
            from backend.auth import jwt
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
            user_id = payload.get("id")
            current_user = db.query(User).filter(User.id == user_id).first()
        except Exception:
            pass

    db_file = db.query(FileItem).filter(FileItem.id == file_id).first()
    if not db_file:
        raise HTTPException(status_code=404, detail="File not found.")
    if not db_file.is_public and (not current_user or (current_user.id != db_file.owner_id and current_user.role != "admin")):
        raise HTTPException(status_code=403, detail="Access denied.")

    content = storage_service.read_file(db_file.stored_name)
    return Response(
        content=content,
        media_type=db_file.mime_type,
        headers={"Content-Disposition": f'inline; filename="{db_file.filename}"'}
    )

@app.get("/api/files/{file_id}/download")
def download_file(
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db_file = db.query(FileItem).filter(FileItem.id == file_id).first()
    if not db_file:
        raise HTTPException(status_code=404, detail="File not found.")
    if db_file.owner_id != current_user.id and current_user.role != "admin" and not db_file.is_public:
        raise HTTPException(status_code=403, detail="Access denied.")

    db_file.download_count += 1
    db.commit()

    # Check S3 presigned URL
    presigned_url = storage_service.generate_presigned_url(db_file.stored_name, db_file.filename)
    if presigned_url:
        return {"download_url": presigned_url, "is_redirect": True}

    content = storage_service.read_file(db_file.stored_name)
    return Response(
        content=content,
        media_type=db_file.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{db_file.filename}"'}
    )

@app.put("/api/files/{file_id}", response_model=FileOut)
def update_file(
    file_id: int,
    file_in: FileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db_file = db.query(FileItem).filter(FileItem.id == file_id).first()
    if not db_file:
        raise HTTPException(status_code=404, detail="File not found.")
    if db_file.owner_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Access denied.")

    if file_in.filename is not None:
        db_file.filename = file_in.filename
    if file_in.folder_id is not None:
        db_file.folder_id = file_in.folder_id
    if file_in.is_public is not None:
        db_file.is_public = file_in.is_public
    if file_in.is_starred is not None:
        db_file.is_starred = file_in.is_starred
    if file_in.is_trashed is not None:
        db_file.is_trashed = file_in.is_trashed

    db.commit()
    db.refresh(db_file)
    return db_file

@app.delete("/api/files/{file_id}")
def delete_file(
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db_file = db.query(FileItem).filter(FileItem.id == file_id).first()
    if not db_file:
        raise HTTPException(status_code=404, detail="File not found.")
    if db_file.owner_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Access denied.")

    # Remove file from S3 / Local storage
    storage_service.delete_file(db_file.stored_name)

    # Deduct user storage used
    if current_user.storage_used_bytes >= db_file.file_size:
        current_user.storage_used_bytes -= db_file.file_size
    else:
        current_user.storage_used_bytes = 0

    db.delete(db_file)
    db.commit()
    return {"message": "File permanently deleted successfully."}


# --- BONUS: SHAREABLE FILE DOWNLOAD LINKS ---

@app.post("/api/shares", response_model=ShareLinkOut, status_code=status.HTTP_201_CREATED)
def create_share_link(
    share_in: ShareLinkCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db_file = db.query(FileItem).filter(FileItem.id == share_in.file_id).first()
    if not db_file:
        raise HTTPException(status_code=404, detail="File not found.")
    if db_file.owner_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Access denied.")

    share_token = uuid.uuid4().hex
    expires_at = None
    if share_in.expires_in_hours:
        expires_at = datetime.utcnow() + timedelta(hours=share_in.expires_in_hours)

    pwd_hash = hash_password(share_in.password) if share_in.password else None

    share_link = ShareLink(
        share_token=share_token,
        file_id=db_file.id,
        creator_id=current_user.id,
        password_hash=pwd_hash,
        expires_at=expires_at,
        max_downloads=share_in.max_downloads or -1,
        current_downloads=0
    )
    db.add(share_link)
    db.commit()
    db.refresh(share_link)

    return ShareLinkOut(
        id=share_link.id,
        share_token=share_link.share_token,
        file_id=db_file.id,
        file_name=db_file.filename,
        file_size=db_file.file_size,
        mime_type=db_file.mime_type,
        category=db_file.category,
        has_password=bool(pwd_hash),
        expires_at=share_link.expires_at,
        max_downloads=share_link.max_downloads,
        current_downloads=share_link.current_downloads,
        created_at=share_link.created_at,
        share_url=f"/share/{share_link.share_token}"
    )

@app.get("/api/shares", response_model=List[ShareLinkOut])
def list_share_links(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    shares = db.query(ShareLink).filter(ShareLink.creator_id == current_user.id).all()
    results = []
    for s in shares:
        file_item = s.file
        results.append(
            ShareLinkOut(
                id=s.id,
                share_token=s.share_token,
                file_id=s.file_id,
                file_name=file_item.filename if file_item else "Deleted File",
                file_size=file_item.file_size if file_item else 0,
                mime_type=file_item.mime_type if file_item else "application/octet-stream",
                category=file_item.category if file_item else "other",
                has_password=bool(s.password_hash),
                expires_at=s.expires_at,
                max_downloads=s.max_downloads,
                current_downloads=s.current_downloads,
                created_at=s.created_at,
                share_url=f"/share/{s.share_token}"
            )
        )
    return results

@app.get("/api/shares/{share_token}", response_model=ShareLinkOut)
def get_share_metadata(share_token: str, db: Session = Depends(get_db)):
    share = db.query(ShareLink).filter(ShareLink.share_token == share_token).first()
    if not share:
        raise HTTPException(status_code=404, detail="Share link invalid or expired.")

    if share.expires_at and datetime.utcnow() > share.expires_at:
        raise HTTPException(status_code=410, detail="Share link has expired.")

    if share.max_downloads != -1 and share.current_downloads >= share.max_downloads:
        raise HTTPException(status_code=410, detail="Download limit reached for this share link.")

    file_item = share.file
    if not file_item:
        raise HTTPException(status_code=404, detail="Associated file no longer exists.")

    return ShareLinkOut(
        id=share.id,
        share_token=share.share_token,
        file_id=share.file_id,
        file_name=file_item.filename,
        file_size=file_item.file_size,
        mime_type=file_item.mime_type,
        category=file_item.category,
        has_password=bool(share.password_hash),
        expires_at=share.expires_at,
        max_downloads=share.max_downloads,
        current_downloads=share.current_downloads,
        created_at=share.created_at,
        share_url=f"/share/{share.share_token}"
    )

@app.post("/api/shares/{share_token}/download")
def download_shared_file(
    share_token: str,
    access_req: Optional[ShareAccessRequest] = None,
    db: Session = Depends(get_db)
):
    share = db.query(ShareLink).filter(ShareLink.share_token == share_token).first()
    if not share:
        raise HTTPException(status_code=404, detail="Share link invalid or expired.")

    if share.expires_at and datetime.utcnow() > share.expires_at:
        raise HTTPException(status_code=410, detail="Share link has expired.")

    if share.max_downloads != -1 and share.current_downloads >= share.max_downloads:
        raise HTTPException(status_code=410, detail="Download limit reached for this share link.")

    if share.password_hash:
        provided_pwd = access_req.password if access_req else ""
        if not provided_pwd or not verify_password(provided_pwd, share.password_hash):
            raise HTTPException(status_code=401, detail="Incorrect password for shareable link.")

    file_item = share.file
    if not file_item:
        raise HTTPException(status_code=404, detail="Associated file no longer exists.")

    share.current_downloads += 1
    file_item.download_count += 1
    db.commit()

    presigned_url = storage_service.generate_presigned_url(file_item.stored_name, file_item.filename)
    if presigned_url:
        return {"download_url": presigned_url, "is_redirect": True}

    content = storage_service.read_file(file_item.stored_name)
    return Response(
        content=content,
        media_type=file_item.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{file_item.filename}"'}
    )

@app.delete("/api/shares/{share_token}")
def revoke_share_link(
    share_token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    share = db.query(ShareLink).filter(ShareLink.share_token == share_token).first()
    if not share:
        raise HTTPException(status_code=404, detail="Share link not found.")
    if share.creator_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Access denied.")

    db.delete(share)
    db.commit()
    return {"message": "Share link revoked successfully."}


# --- STORAGE STATISTICS & FOLDERS ---

@app.get("/api/stats", response_model=StorageStatsOut)
def get_storage_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    categories_query = db.query(
        FileItem.category,
        func.count(FileItem.id).label("count"),
        func.sum(FileItem.file_size).label("total_bytes")
    ).filter(
        FileItem.owner_id == current_user.id,
        FileItem.is_trashed == False
    ).group_by(FileItem.category).all()

    category_stats = [
        CategoryStat(category=cat, count=cnt, total_bytes=bytes_sum or 0)
        for cat, cnt, bytes_sum in categories_query
    ]

    total_files = sum(c.count for c in category_stats)
    storage_used = current_user.storage_used_bytes
    quota = current_user.storage_quota_bytes
    percentage = round((storage_used / quota) * 100, 2) if quota > 0 else 0.0

    return StorageStatsOut(
        storage_used_bytes=storage_used,
        storage_quota_bytes=quota,
        usage_percentage=percentage,
        total_files=total_files,
        categories=category_stats
    )

@app.post("/api/folders", response_model=FolderOut, status_code=201)
def create_folder(
    folder_in: FolderCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    folder = Folder(
        name=folder_in.name,
        owner_id=current_user.id,
        parent_id=folder_in.parent_id
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder

@app.get("/api/folders", response_model=List[FolderOut])
def list_folders(
    parent_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return db.query(Folder).filter(
        Folder.owner_id == current_user.id,
        Folder.parent_id == parent_id
    ).all()


# --- SERVE FRONTEND STATIC FILES ---

frontend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))
if os.path.exists(frontend_dir):
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")

    @app.get("/")
    def serve_frontend():
        return FileResponse(os.path.join(frontend_dir, "index.html"))

    @app.get("/share/{share_token}")
    def serve_share_page(share_token: str):
        return FileResponse(os.path.join(frontend_dir, "index.html"))
