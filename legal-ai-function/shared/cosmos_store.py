# ============================================================================
# FILE: shared/cosmos_store.py
# Cosmos DB Manager for Metadata Storage
# ============================================================================

import os
import logging
from typing import Dict, Optional, List
from azure.cosmos import CosmosClient, PartitionKey, exceptions

logger = logging.getLogger(__name__)


class CosmosDBManager:
    """
    Manages metadata storage in Cosmos DB
    
    Stores:
    - Analysis metadata (NOT raw AI responses)
    - Document processing history
    - Usage analytics
    
    Does NOT store:
    - Full AI responses (too large)
    - Raw document content
    - Detailed analysis results
    """
    
    def __init__(self):
        # Get configuration
        self.endpoint = os.getenv("COSMOS_ENDPOINT")
        self.key = os.getenv("COSMOS_KEY")
        self.database_name = os.getenv("COSMOS_DATABASE", "legal-intelligence")
        self.container_name = os.getenv("COSMOS_CONTAINER", "analysis-metadata")
        
        if not self.endpoint or not self.key:
            logger.warning("Cosmos DB not configured - metadata storage disabled")
            self.enabled = False
            return
        
        self.enabled = True
        
        # Initialize client
        self.client = CosmosClient(self.endpoint, self.key)
        
        # Ensure database and container exist
        self._ensure_database_exists()
        self._ensure_container_exists()
    
    def _ensure_database_exists(self):
        """Create database if it doesn't exist"""
        try:
            self.database = self.client.create_database_if_not_exists(
                id=self.database_name
            )
            logger.info(f"Database ready: {self.database_name}")
        except Exception as e:
            logger.error(f"Database creation error: {str(e)}")
            raise
    
    def _ensure_container_exists(self):
        """Create container if it doesn't exist"""
        try:
            self.container = self.database.create_container_if_not_exists(
                id=self.container_name,
                partition_key=PartitionKey(path="/company_name"),
                default_ttl=None  # No auto-expiration
            )
            logger.info(f"Container ready: {self.container_name}")
        except Exception as e:
            logger.error(f"Container creation error: {str(e)}")
            raise
    
    def store_analysis_metadata(self, metadata: Dict):
        """
        Store analysis metadata (NOT full AI response)
        
        Args:
            metadata: Dict with analysis summary information
        """
        
        if not self.enabled:
            logger.info("Cosmos DB disabled - skipping metadata storage")
            return
        
        try:
            self.container.create_item(body=metadata)
            logger.info(f"Metadata stored: {metadata.get('id')}")
            
        except exceptions.CosmosResourceExistsError:
            logger.warning(f"Metadata already exists: {metadata.get('id')}")
            # Update existing
            self.container.upsert_item(body=metadata)
            
        except Exception as e:
            logger.error(f"Cosmos DB storage error: {str(e)}")
            # Don't fail the request if metadata storage fails
    
    def get_analysis_metadata(self, analysis_id: str, 
                             company_name: str) -> Optional[Dict]:
        """Retrieve analysis metadata by ID"""
        
        if not self.enabled:
            return None
        
        try:
            item = self.container.read_item(
                item=analysis_id,
                partition_key=company_name
            )
            return item
            
        except exceptions.CosmosResourceNotFoundError:
            logger.warning(f"Metadata not found: {analysis_id}")
            return None
            
        except Exception as e:
            logger.error(f"Metadata retrieval error: {str(e)}")
            return None
    
    def list_company_analyses(self, company_name: str, 
                             limit: int = 10) -> List[Dict]:
        """List all analyses for a company"""
        
        if not self.enabled:
            return []
        
        try:
            query = f"SELECT * FROM c WHERE c.company_name = '{company_name}' ORDER BY c.analysis_timestamp DESC OFFSET 0 LIMIT {limit}"
            
            items = list(self.container.query_items(
                query=query,
                enable_cross_partition_query=False,
                partition_key=company_name
            ))
            
            return items
            
        except Exception as e:
            logger.error(f"Query error: {str(e)}")
            return []
    
    def get_usage_statistics(self) -> Dict:
        """Get usage statistics across all analyses"""
        
        if not self.enabled:
            return {}
        
        try:
            # Count total analyses
            count_query = "SELECT VALUE COUNT(1) FROM c"
            count = list(self.container.query_items(
                query=count_query,
                enable_cross_partition_query=True
            ))[0]
            
            # Get practice area distribution
            practice_query = "SELECT c.practice_area, COUNT(1) as count FROM c GROUP BY c.practice_area"
            practice_distribution = list(self.container.query_items(
                query=practice_query,
                enable_cross_partition_query=True
            ))
            
            return {
                "total_analyses": count,
                "practice_area_distribution": practice_distribution
            }
            
        except Exception as e:
            logger.error(f"Statistics query error: {str(e)}")
            return {}
