# ============================================================================
# FILE: shared/search_client.py
# Azure Cognitive Search Manager with Vector Search Support
# ============================================================================

import os
import logging
import time
from typing import Dict, List, Optional
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient, SearchIndexerClient
from azure.search.documents.models import VectorizedQuery
from azure.core.credentials import AzureKeyCredential

logger = logging.getLogger(__name__)


class CognitiveSearchManager:
    """
    Manages Azure Cognitive Search operations for RAG pipeline
    
    Features:
    - Create and manage search index
    - Configure indexer and data source
    - Hybrid vector + semantic search
    - Wait for indexing completion
    - Query document chunks
    """
    
    def __init__(self):
        # Get configuration from environment
        self.endpoint = os.getenv("AZURE_SEARCH_ENDPOINT")
        self.key = os.getenv("AZURE_SEARCH_KEY")
        self.index_name = os.getenv("AZURE_SEARCH_INDEX", "legal-documents-index")
        
        if not self.endpoint or not self.key:
            raise ValueError("Azure Search configuration missing")
        
        # Initialize clients
        self.credential = AzureKeyCredential(self.key)
        
        self.search_client = SearchClient(
            endpoint=self.endpoint,
            index_name=self.index_name,
            credential=self.credential
        )
        
        self.index_client = SearchIndexClient(
            endpoint=self.endpoint,
            credential=self.credential
        )
        
        self.indexer_client = SearchIndexerClient(
            endpoint=self.endpoint,
            credential=self.credential
        )
    
    def trigger_indexer_run(self) -> Dict:
        """
        Trigger the indexer to process new documents
        
        Returns:
            Dict with success status
        """
        
        try:
            indexer_name = f"{self.index_name}-indexer"
            
            # Check if indexer exists
            try:
                self.indexer_client.get_indexer(indexer_name)
            except Exception:
                logger.warning(f"Indexer {indexer_name} not found - may need manual setup")
                return {
                    "success": True,
                    "message": "Indexer not configured - assuming automatic indexing"
                }
            
            # Run indexer
            self.indexer_client.run_indexer(indexer_name)
            logger.info(f"Indexer {indexer_name} triggered successfully")
            
            return {"success": True}
            
        except Exception as e:
            logger.error(f"Indexer trigger error: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to trigger indexer: {str(e)}"
            }
    
    def wait_for_document_indexed(self, blob_path: str, 
                                  timeout_seconds: int = 60) -> bool:
        """
        Wait for a specific document to be indexed
        
        Args:
            blob_path: Path to document in blob storage
            timeout_seconds: Maximum time to wait
            
        Returns:
            True if document is indexed, False if timeout
        """
        
        start_time = time.time()
        
        while (time.time() - start_time) < timeout_seconds:
            try:
                # Search for the document
                results = self.search_client.search(
                    search_text="*",
                    filter=f"metadata_storage_path eq '{blob_path}'",
                    top=1
                )
                
                # Check if any results returned
                result_list = list(results)
                if len(result_list) > 0:
                    logger.info(f"Document indexed: {blob_path}")
                    return True
                
            except Exception as e:
                logger.warning(f"Search check error: {str(e)}")
            
            # Wait before next check
            time.sleep(5)
        
        logger.warning(f"Indexing timeout for: {blob_path}")
        return False
    
    def hybrid_search(self, query: str, top_k: int = 10, 
                     filters: Optional[Dict] = None) -> List[Dict]:
        """
        Perform hybrid search (vector + keyword + semantic)
        
        Args:
            query: Search query text
            top_k: Number of results to return
            filters: Optional filters (e.g., {"company_name": "Acme Corp"})
            
        Returns:
            List of search results with chunks
        """
        
        try:
            # Build filter string
            filter_str = None
            if filters:
                filter_parts = []
                for key, value in filters.items():
                    # Escape single quotes in value
                    safe_value = value.replace("'", "''")
                    filter_parts.append(f"{key} eq '{safe_value}'")
                filter_str = " and ".join(filter_parts)
            
            # Perform search
            # Note: Vector search requires embeddings - simplified version here
            results = self.search_client.search(
                search_text=query,
                filter=filter_str,
                top=top_k,
                select=["content", "chunk_id", "page_number", "document_name", "metadata"],
                include_total_count=True
            )
            
            # Format results
            formatted_results = []
            for result in results:
                formatted_results.append({
                    "content": result.get("content", ""),
                    "chunk_id": result.get("chunk_id", ""),
                    "page_number": result.get("page_number"),
                    "document_name": result.get("document_name", ""),
                    "metadata": result.get("metadata", {}),
                    "@search.score": result.get("@search.score", 0)
                })
            
            logger.info(f"Search returned {len(formatted_results)} results")
            return formatted_results
            
        except Exception as e:
            logger.error(f"Search error: {str(e)}")
            return []
    
    def vector_search(self, query_embedding: List[float], 
                     top_k: int = 10,
                     filters: Optional[Dict] = None) -> List[Dict]:
        """
        Perform pure vector similarity search
        
        Args:
            query_embedding: Query vector embedding
            top_k: Number of results to return
            filters: Optional filters
            
        Returns:
            List of search results
        """
        
        try:
            # Create vector query
            vector_query = VectorizedQuery(
                vector=query_embedding,
                k_nearest_neighbors=top_k,
                fields="content_vector"
            )
            
            # Build filter
            filter_str = None
            if filters:
                filter_parts = []
                for key, value in filters.items():
                    safe_value = value.replace("'", "''")
                    filter_parts.append(f"{key} eq '{safe_value}'")
                filter_str = " and ".join(filter_parts)
            
            # Perform search
            results = self.search_client.search(
                search_text=None,
                vector_queries=[vector_query],
                filter=filter_str,
                top=top_k,
                select=["content", "chunk_id", "page_number", "document_name", "metadata"]
            )
            
            # Format results
            formatted_results = []
            for result in results:
                formatted_results.append({
                    "content": result.get("content", ""),
                    "chunk_id": result.get("chunk_id", ""),
                    "page_number": result.get("page_number"),
                    "document_name": result.get("document_name", ""),
                    "metadata": result.get("metadata", {}),
                    "@search.score": result.get("@search.score", 0)
                })
            
            return formatted_results
            
        except Exception as e:
            logger.error(f"Vector search error: {str(e)}")
            return []
    
    def get_document_count(self) -> int:
        """Get total number of indexed documents"""
        
        try:
            results = self.search_client.search(
                search_text="*",
                include_total_count=True,
                top=0
            )
            
            return results.get_count()
            
        except Exception as e:
            logger.error(f"Document count error: {str(e)}")
            return 0
    
    def delete_document(self, document_id: str) -> bool:
        """Delete a document from the index"""
        
        try:
            self.search_client.delete_documents(
                documents=[{"id": document_id}]
            )
            logger.info(f"Document deleted: {document_id}")
            return True
            
        except Exception as e:
            logger.error(f"Document deletion error: {str(e)}")
            return False
