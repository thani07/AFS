# ============================================================================
# FILE: shared/blob_loader.py
# Azure Blob Storage Manager for Document Upload
# ============================================================================

import os
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional
from azure.storage.blob import BlobServiceClient, BlobClient, ContainerClient
from azure.storage.blob import ContentSettings
from azure.core.exceptions import ResourceExistsError, AzureError

logger = logging.getLogger(__name__)


class BlobStorageManager:
    """
    Manages document uploads to Azure Blob Storage
    
    Features:
    - Upload documents with metadata
    - Generate SAS URLs for secure access
    - Organize documents by company/date
    - Track document versions
    """
    
    def __init__(self):
        # Get configuration from environment
        self.connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
        self.container_name = os.getenv("BLOB_CONTAINER_NAME", "legal-documents")
        
        if not self.connection_string:
            raise ValueError("AZURE_STORAGE_CONNECTION_STRING not configured")
        
        # Initialize Blob Service Client
        self.blob_service_client = BlobServiceClient.from_connection_string(
            self.connection_string
        )
        
        # Ensure container exists
        self._ensure_container_exists()
    
    def _ensure_container_exists(self):
        """Create container if it doesn't exist"""
        try:
            container_client = self.blob_service_client.get_container_client(
                self.container_name
            )
            
            if not container_client.exists():
                container_client.create_container()
                logger.info(f"Created container: {self.container_name}")
                
                # Set container metadata
                container_client.set_container_metadata({
                    "purpose": "legal-intelligence-documents",
                    "created": datetime.utcnow().isoformat()
                })
            
        except ResourceExistsError:
            logger.info(f"Container already exists: {self.container_name}")
        except Exception as e:
            logger.error(f"Error ensuring container exists: {str(e)}")
            raise
    
    def upload_document(self, document_file, filename: str, 
                       metadata: Dict) -> Dict:
        """
        Upload document to Blob Storage with metadata
        
        Args:
            document_file: File object or bytes to upload
            filename: Original filename
            metadata: Dict with company_name, practice_area, etc.
            
        Returns:
            Dict with success status, blob_url, and blob_path
        """
        
        try:
            # Generate unique blob path
            blob_path = self._generate_blob_path(filename, metadata)
            
            # Get blob client
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name,
                blob=blob_path
            )
            
            # Read file content
            if hasattr(document_file, 'read'):
                file_content = document_file.read()
            else:
                file_content = document_file
            
            # Determine content type
            content_type = self._get_content_type(filename)
            
            # Upload blob with metadata
            blob_client.upload_blob(
                file_content,
                overwrite=True,
                metadata=metadata,
                content_settings=ContentSettings(content_type=content_type)
            )
            
            # Get blob URL
            blob_url = blob_client.url
            
            logger.info(f"Document uploaded successfully: {blob_path}")
            
            return {
                "success": True,
                "blob_url": blob_url,
                "blob_path": blob_path,
                "container": self.container_name
            }
            
        except AzureError as e:
            logger.error(f"Azure Blob upload error: {str(e)}")
            return {
                "success": False,
                "error": f"Blob upload failed: {str(e)}"
            }
        except Exception as e:
            logger.error(f"Unexpected upload error: {str(e)}")
            return {
                "success": False,
                "error": f"Upload failed: {str(e)}"
            }
    
    def _generate_blob_path(self, filename: str, metadata: Dict) -> str:
        """
        Generate organized blob path
        
        Format: company-name/YYYY/MM/DD/timestamp-filename.ext
        """
        
        company_name = metadata.get("company_name", "unknown")
        analysis_id = metadata.get("analysis_id", "unknown")
        
        # Clean company name for path
        clean_company = company_name.replace(" ", "-").lower()
        clean_company = "".join(c for c in clean_company if c.isalnum() or c == "-")
        
        # Get date components
        now = datetime.utcnow()
        year = now.strftime("%Y")
        month = now.strftime("%m")
        day = now.strftime("%d")
        
        # Create path
        blob_path = f"{clean_company}/{year}/{month}/{day}/{analysis_id}-{filename}"
        
        return blob_path
    
    def _get_content_type(self, filename: str) -> str:
        """Determine content type from filename"""
        
        ext = os.path.splitext(filename.lower())[1]
        
        content_types = {
            ".pdf": "application/pdf",
            ".doc": "application/msword",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".txt": "text/plain"
        }
        
        return content_types.get(ext, "application/octet-stream")
    
    def get_blob_sas_url(self, blob_path: str, expiry_hours: int = 24) -> str:
        """
        Generate SAS URL for secure blob access
        
        Args:
            blob_path: Path to blob in container
            expiry_hours: Hours until SAS token expires
            
        Returns:
            SAS URL string
        """
        
        try:
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name,
                blob=blob_path
            )
            
            # Generate SAS token
            from azure.storage.blob import generate_blob_sas, BlobSasPermissions
            
            sas_token = generate_blob_sas(
                account_name=blob_client.account_name,
                container_name=self.container_name,
                blob_name=blob_path,
                account_key=self._get_account_key(),
                permission=BlobSasPermissions(read=True),
                expiry=datetime.utcnow() + timedelta(hours=expiry_hours)
            )
            
            sas_url = f"{blob_client.url}?{sas_token}"
            return sas_url
            
        except Exception as e:
            logger.error(f"SAS URL generation error: {str(e)}")
            return blob_client.url
    
    def _get_account_key(self) -> str:
        """Extract account key from connection string"""
        
        parts = self.connection_string.split(";")
        for part in parts:
            if part.startswith("AccountKey="):
                return part.split("=", 1)[1]
        
        raise ValueError("AccountKey not found in connection string")
    
    def download_blob(self, blob_path: str) -> bytes:
        """Download blob content"""
        
        try:
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name,
                blob=blob_path
            )
            
            blob_data = blob_client.download_blob()
            return blob_data.readall()
            
        except Exception as e:
            logger.error(f"Blob download error: {str(e)}")
            raise
    
    def delete_blob(self, blob_path: str) -> bool:
        """Delete blob from storage"""
        
        try:
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name,
                blob=blob_path
            )
            
            blob_client.delete_blob()
            logger.info(f"Blob deleted: {blob_path}")
            return True
            
        except Exception as e:
            logger.error(f"Blob deletion error: {str(e)}")
            return False
    
    def list_blobs_by_company(self, company_name: str) -> list:
        """List all blobs for a specific company"""
        
        try:
            clean_company = company_name.replace(" ", "-").lower()
            container_client = self.blob_service_client.get_container_client(
                self.container_name
            )
            
            blobs = []
            blob_list = container_client.list_blobs(name_starts_with=clean_company)
            
            for blob in blob_list:
                blobs.append({
                    "name": blob.name,
                    "size": blob.size,
                    "created": blob.creation_time.isoformat() if blob.creation_time else None,
                    "metadata": blob.metadata
                })
            
            return blobs
            
        except Exception as e:
            logger.error(f"Blob listing error: {str(e)}")
            return []
