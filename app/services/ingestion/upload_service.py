"""
Resume upload service for handling file uploads and storage.
"""
import os
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from app.core.config import settings
from app.core.errors import ValidationError, ParsingError
from app.core.logging import get_logger
from app.domain.resume import Resume, ResumeStatus

logger = get_logger(__name__)


class UploadService:
    """
    Service for handling resume file uploads.
    """
    
    ALLOWED_EXTENSIONS = {".pdf", ".docx"}
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    
    def __init__(self):
        self.storage_path = Path(settings.BLOB_STORAGE_PATH)
        self.storage_path.mkdir(parents=True, exist_ok=True)
    
    def validate_file(self, filename: str, file_size: int) -> None:
        """
        Validate uploaded file.
        
        Args:
            filename: File name
            file_size: File size in bytes
            
        Raises:
            ValidationError: If file is invalid
        """
        # Check extension
        ext = Path(filename).suffix.lower()
        if ext not in self.ALLOWED_EXTENSIONS:
            raise ValidationError(
                f"Invalid file type. Allowed: {', '.join(self.ALLOWED_EXTENSIONS)}",
                {"filename": filename, "extension": ext}
            )
        
        # Check size
        if file_size > self.MAX_FILE_SIZE:
            raise ValidationError(
                f"File too large. Maximum size: {self.MAX_FILE_SIZE / 1024 / 1024}MB",
                {"filename": filename, "size": file_size}
            )
        
        logger.info(f"File validation passed: {filename}")
    
    async def save_file(
        self,
        file: BinaryIO,
        filename: str,
        file_size: int,
        user_id: str | None = None
    ) -> Resume:
        """
        Save uploaded file to storage.
        
        Args:
            file: File object
            filename: Original filename
            file_size: File size in bytes
            user_id: Optional user ID
            
        Returns:
            Resume: Created resume entity
            
        Raises:
            ValidationError: If file is invalid
        """
        # Validate file
        self.validate_file(filename, file_size)
        
        # Generate unique ID and path
        resume_id = str(uuid4())
        ext = Path(filename).suffix.lower()
        stored_filename = f"{resume_id}{ext}"
        file_path = self.storage_path / stored_filename
        
        try:
            # Save file to disk
            with open(file_path, "wb") as f:
                content = file.read()
                f.write(content)
            
            logger.info(f"File saved: {stored_filename}")
            
            # Create resume entity
            resume = Resume(
                id=resume_id,
                user_id=user_id,
                filename=filename,
                file_path=str(file_path),
                file_size=file_size,
                file_type=ext[1:],  # Remove dot from extension
                status=ResumeStatus.UPLOADED,
            )
            
            return resume
            
        except Exception as e:
            logger.error(f"Error saving file: {e}")
            # Clean up file if it was created
            if file_path.exists():
                file_path.unlink()
            raise ParsingError(f"Failed to save file: {str(e)}")
    
    def get_file_path(self, resume_id: str, file_type: str) -> Path:
        """
        Get full file path for a resume.
        
        Args:
            resume_id: Resume ID
            file_type: File extension (without dot)
            
        Returns:
            Path: Full file path
        """
        filename = f"{resume_id}.{file_type}"
        return self.storage_path / filename
    
    async def delete_file(self, resume_id: str, file_type: str) -> bool:
        """
        Delete resume file from storage.
        
        Args:
            resume_id: Resume ID
            file_type: File extension
            
        Returns:
            bool: True if deleted, False if not found
        """
        file_path = self.get_file_path(resume_id, file_type)
        
        if file_path.exists():
            file_path.unlink()
            logger.info(f"File deleted: {resume_id}.{file_type}")
            return True
        
        logger.warning(f"File not found: {resume_id}.{file_type}")
        return False
