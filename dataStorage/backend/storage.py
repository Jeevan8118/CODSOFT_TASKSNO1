import os
import hashlib
import logging
from fastapi import HTTPException, status
from backend.config import settings

logger = logging.getLogger("datastorage.storage")

# Safe import for boto3
try:
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError
    BOTO3_AVAILABLE = True
except ImportError:
    boto3 = None
    BotoCoreError = Exception
    ClientError = Exception
    BOTO3_AVAILABLE = False
    logger.warning("boto3 library is not installed. Cloud S3 storage will default to local disk storage.")

# Banned dangerous executable extensions for security validation
BANNED_EXTENSIONS = {".exe", ".bat", ".cmd", ".vbs", ".msi", ".com", ".scr", ".pif", ".application", ".gadget"}

class StorageService:
    def __init__(self):
        self.use_s3 = False
        self.s3_client = None
        self.bucket_name = settings.AWS_BUCKET_NAME

        if BOTO3_AVAILABLE and settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY and settings.AWS_BUCKET_NAME:
            try:
                kwargs = {
                    "aws_access_key_id": settings.AWS_ACCESS_KEY_ID,
                    "aws_secret_access_key": settings.AWS_SECRET_ACCESS_KEY,
                    "region_name": settings.AWS_REGION,
                }
                if settings.AWS_ENDPOINT_URL:
                    kwargs["endpoint_url"] = settings.AWS_ENDPOINT_URL
                
                self.s3_client = boto3.client("s3", **kwargs)
                self.use_s3 = True
                logger.info(f"Initialized AWS S3 Cloud Storage service (Bucket: {self.bucket_name})")
            except Exception as e:
                logger.warning(f"Failed to initialize S3 client ({e}). Falling back to local disk storage.")
                self.use_s3 = False
        else:
            logger.info(f"S3 credentials or boto3 library unconfigured. Using local disk storage fallback at '{settings.LOCAL_STORAGE_DIR}'")

    def validate_file(self, filename: str, file_size: int):
        """Validates file size and file extension security."""
        ext = os.path.splitext(filename)[1].lower()
        if ext in BANNED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File extension '{ext}' is forbidden for security reasons."
            )
        
        max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
        if file_size > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File size exceeds maximum allowed size of {settings.MAX_FILE_SIZE_MB} MB."
            )

    def determine_category(self, filename: str, mime_type: str) -> str:
        """Determines category based on mime type and extension."""
        ext = os.path.splitext(filename)[1].lower()
        mime = mime_type.lower()

        if mime.startswith("image/") or ext in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".ico"}:
            return "image"
        if mime.startswith("video/") or ext in {".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv"}:
            return "video"
        if mime.startswith("audio/") or ext in {".mp3", ".wav", ".ogg", ".aac", ".flac", ".m4a"}:
            return "audio"
        if mime == "application/pdf" or ext in {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".rtf", ".odt", ".csv", ".md"}:
            return "document"
        if ext in {".zip", ".tar", ".gz", ".7z", ".rar", ".bz2"}:
            return "archive"
        if ext in {".py", ".js", ".html", ".css", ".json", ".xml", ".java", ".cpp", ".c", ".h", ".cs", ".php", ".rb", ".go", ".ts", ".sql", ".sh"}:
            return "code"
        
        return "other"

    def calculate_checksum(self, content: bytes) -> str:
        """Calculates SHA-256 checksum of file content."""
        return hashlib.sha256(content).hexdigest()

    def save_file(self, content: bytes, stored_name: str, mime_type: str) -> str:
        """
        Saves file content to AWS S3 or Local Disk Storage.
        Returns the storage path identifier.
        """
        if self.use_s3 and self.s3_client:
            try:
                self.s3_client.put_object(
                    Bucket=self.bucket_name,
                    Key=stored_name,
                    Body=content,
                    ContentType=mime_type
                )
                storage_path = f"s3://{self.bucket_name}/{stored_name}"
                logger.info(f"Uploaded file to S3: {storage_path}")
                return storage_path
            except (BotoCoreError, ClientError) as e:
                logger.error(f"S3 upload error ({e}). Falling back to local save.")

        # Local storage fallback
        local_path = os.path.join(settings.LOCAL_STORAGE_DIR, stored_name)
        with open(local_path, "wb") as f:
            f.write(content)
        logger.info(f"Saved file to local storage: {local_path}")
        return f"local://{stored_name}"

    def read_file(self, stored_name: str) -> bytes:
        """Reads file content from S3 or local storage."""
        if self.use_s3 and self.s3_client:
            try:
                response = self.s3_client.get_object(Bucket=self.bucket_name, Key=stored_name)
                return response["Body"].read()
            except (BotoCoreError, ClientError) as e:
                logger.error(f"S3 read error ({e}). Attempting local read.")

        local_path = os.path.join(settings.LOCAL_STORAGE_DIR, stored_name)
        if not os.path.exists(local_path):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File content not found in storage."
            )
        with open(local_path, "rb") as f:
            return f.read()

    def delete_file(self, stored_name: str):
        """Deletes file from S3 or local storage."""
        if self.use_s3 and self.s3_client:
            try:
                self.s3_client.delete_object(Bucket=self.bucket_name, Key=stored_name)
                logger.info(f"Deleted S3 object: {stored_name}")
                return
            except (BotoCoreError, ClientError) as e:
                logger.error(f"Failed to delete S3 object ({e}).")

        local_path = os.path.join(settings.LOCAL_STORAGE_DIR, stored_name)
        if os.path.exists(local_path):
            try:
                os.remove(local_path)
                logger.info(f"Deleted local file: {local_path}")
            except Exception as e:
                logger.error(f"Failed to delete local file ({e}).")

    def generate_presigned_url(self, stored_name: str, filename: str, expiration: int = 3600) -> str:
        """Generates S3 presigned download URL or null if local."""
        if self.use_s3 and self.s3_client:
            try:
                url = self.s3_client.generate_presigned_url(
                    "get_object",
                    Params={
                        "Bucket": self.bucket_name,
                        "Key": stored_name,
                        "ResponseContentDisposition": f'attachment; filename="{filename}"'
                    },
                    ExpiresIn=expiration
                )
                return url
            except (BotoCoreError, ClientError) as e:
                logger.error(f"Failed to generate S3 presigned URL ({e}).")
        return ""

storage_service = StorageService()
