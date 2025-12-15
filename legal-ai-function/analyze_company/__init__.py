# ============================================================================
# FILE: analyze_company/__init__.py
# Main Azure Function - Single Endpoint for Complete RAG Workflow
# ============================================================================

import azure.functions as func
import logging
import json
import tempfile
import os
from datetime import datetime
from typing import Optional, Dict, List
import sys

# Add shared modules to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from shared.blob_loader import BlobStorageManager
from shared.search_client import CognitiveSearchManager
from shared.openai_client import AzureOpenAIClient
from shared.cosmos_store import CosmosDBManager
from shared.prompts import PromptManager

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class LegalIntelligenceOrchestrator:
    """
    Main orchestrator for RAG-based legal intelligence workflow
    
    Workflow:
    1. Validate request (company_name, practice_area, document)
    2. Upload document to Blob Storage with metadata
    3. Trigger/wait for Cognitive Search indexing
    4. Perform vector + semantic search to retrieve relevant chunks
    5. Send retrieved chunks to LLM for analysis
    6. Return structured response
    7. Store result metadata in Cosmos DB
    """
    
    def __init__(self):
        self.blob_manager = BlobStorageManager()
        self.search_manager = CognitiveSearchManager()
        self.openai_client = AzureOpenAIClient()
        self.cosmos_manager = CosmosDBManager()
        self.prompt_manager = PromptManager()
        
    def process_request(self, company_name: str, practice_area: str, 
                       document_file, filename: str) -> Dict:
        """
        Main processing pipeline for legal intelligence analysis
        
        Args:
            company_name: Name of the company to analyze
            practice_area: Legal practice area (Compliance, Corporate, etc.)
            document_file: File object/bytes from upload
            filename: Original filename of uploaded document
            
        Returns:
            Dict with analysis results or error information
        """
        
        analysis_id = self._generate_analysis_id(company_name)
        
        try:
            logger.info(f"[{analysis_id}] Starting RAG workflow for {company_name}")
            
            # STEP 1: Validate inputs
            validation_result = self._validate_inputs(
                company_name, practice_area, filename
            )
            if not validation_result["valid"]:
                return self._error_response(
                    "VALIDATION_ERROR", 
                    validation_result["error"]
                )
            
            # STEP 2: Upload document to Blob Storage
            logger.info(f"[{analysis_id}] Uploading document to Blob Storage")
            blob_result = self._upload_to_blob_storage(
                document_file,
                filename,
                company_name,
                practice_area,
                analysis_id
            )
            
            if not blob_result["success"]:
                return self._error_response(
                    "BLOB_UPLOAD_FAILED",
                    blob_result["error"]
                )
            
            blob_url = blob_result["blob_url"]
            blob_path = blob_result["blob_path"]
            
            # STEP 3: Trigger/Ensure Cognitive Search Indexing
            logger.info(f"[{analysis_id}] Triggering Cognitive Search indexing")
            indexing_result = self._ensure_document_indexed(
                blob_path,
                company_name,
                practice_area,
                analysis_id
            )
            
            if not indexing_result["success"]:
                return self._error_response(
                    "INDEXING_FAILED",
                    indexing_result["error"]
                )
            
            # STEP 4: Perform Vector + Semantic Search
            logger.info(f"[{analysis_id}] Performing vector search for relevant chunks")
            search_result = self._search_relevant_chunks(
                company_name,
                practice_area,
                analysis_id
            )
            
            if not search_result["success"]:
                return self._error_response(
                    "SEARCH_FAILED",
                    search_result["error"]
                )
            
            relevant_chunks = search_result["chunks"]
            
            if not relevant_chunks:
                return self._error_response(
                    "NO_RELEVANT_CONTENT",
                    "No relevant content found in the uploaded document"
                )
            
            # STEP 5: Get attorney profiles (from existing system)
            attorney_profiles = self._get_attorney_profiles(practice_area)
            
            # STEP 6: LLM Analysis with Retrieved Chunks
            logger.info(f"[{analysis_id}] Performing LLM analysis on retrieved chunks")
            llm_result = self._perform_llm_analysis(
                company_name,
                practice_area,
                relevant_chunks,
                attorney_profiles,
                analysis_id
            )
            
            if not llm_result["success"]:
                return self._error_response(
                    "LLM_ANALYSIS_FAILED",
                    llm_result["error"]
                )
            
            analysis_output = llm_result["analysis"]
            
            # STEP 7: Store result metadata in Cosmos DB
            logger.info(f"[{analysis_id}] Storing analysis metadata")
            self._store_analysis_metadata(
                analysis_id,
                company_name,
                practice_area,
                blob_url,
                analysis_output
            )
            
            # STEP 8: Return structured response
            return {
                "success": True,
                "analysis_id": analysis_id,
                "data": analysis_output,
                "document_url": blob_url,
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"[{analysis_id}] Unexpected error: {str(e)}", exc_info=True)
            return self._error_response("INTERNAL_ERROR", str(e))
    
    def _validate_inputs(self, company_name: str, practice_area: str, 
                        filename: str) -> Dict:
        """Validate all inputs"""
        
        if not company_name or len(company_name.strip()) < 2:
            return {
                "valid": False,
                "error": "Company name must be at least 2 characters"
            }
        
        if not practice_area or practice_area.strip() == "":
            return {
                "valid": False,
                "error": "Practice area is required"
            }
        
        valid_practice_areas = [
            "Any", "Compliance", "Corporate", "Employment", 
            "IP", "Litigation", "M&A", "Real Estate", "Tax"
        ]
        
        if practice_area not in valid_practice_areas:
            return {
                "valid": False,
                "error": f"Invalid practice area. Must be one of: {', '.join(valid_practice_areas)}"
            }
        
        if not filename:
            return {
                "valid": False,
                "error": "Document filename is required"
            }
        
        # Check file extension
        allowed_extensions = ['.pdf', '.doc', '.docx', '.txt']
        file_ext = os.path.splitext(filename.lower())[1]
        
        if file_ext not in allowed_extensions:
            return {
                "valid": False,
                "error": f"Unsupported file type. Allowed: {', '.join(allowed_extensions)}"
            }
        
        return {"valid": True}
    
    def _upload_to_blob_storage(self, document_file, filename: str,
                                company_name: str, practice_area: str,
                                analysis_id: str) -> Dict:
        """Upload document to Azure Blob Storage with metadata"""
        
        try:
            # Create metadata
            metadata = {
                "company_name": company_name,
                "practice_area": practice_area,
                "analysis_id": analysis_id,
                "upload_timestamp": datetime.utcnow().isoformat(),
                "original_filename": filename
            }
            
            # Upload to blob storage
            result = self.blob_manager.upload_document(
                document_file,
                filename,
                metadata
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Blob upload error: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to upload document: {str(e)}"
            }
    
    def _ensure_document_indexed(self, blob_path: str, company_name: str,
                                 practice_area: str, analysis_id: str) -> Dict:
        """
        Ensure document is indexed in Cognitive Search
        
        Two approaches:
        1. Wait for indexer to run (polling approach)
        2. Assume eventual consistency (return immediately)
        
        This implementation uses approach #1 for accuracy
        """
        
        try:
            # Trigger indexer run
            indexer_result = self.search_manager.trigger_indexer_run()
            
            if not indexer_result["success"]:
                return indexer_result
            
            # Wait for document to be indexed (with timeout)
            indexed = self.search_manager.wait_for_document_indexed(
                blob_path,
                timeout_seconds=60
            )
            
            if indexed:
                logger.info(f"[{analysis_id}] Document successfully indexed")
                return {"success": True}
            else:
                logger.warning(f"[{analysis_id}] Document indexing timeout")
                return {
                    "success": False,
                    "error": "Document indexing timeout - please retry in a few moments"
                }
            
        except Exception as e:
            logger.error(f"Indexing error: {str(e)}")
            return {
                "success": False,
                "error": f"Indexing failed: {str(e)}"
            }
    
    def _search_relevant_chunks(self, company_name: str, practice_area: str,
                               analysis_id: str) -> Dict:
        """
        Perform vector + semantic search to retrieve relevant document chunks
        """
        
        try:
            # Create search query
            search_query = self.prompt_manager.create_search_query(
                company_name,
                practice_area
            )
            
            # Perform hybrid search (vector + semantic)
            search_results = self.search_manager.hybrid_search(
                query=search_query,
                top_k=10,
                filters={
                    "company_name": company_name
                }
            )
            
            if not search_results:
                return {
                    "success": False,
                    "error": "No search results found"
                }
            
            # Extract and format chunks
            chunks = []
            for result in search_results:
                chunks.append({
                    "content": result.get("content", ""),
                    "chunk_id": result.get("chunk_id", ""),
                    "page_number": result.get("page_number"),
                    "score": result.get("@search.score", 0),
                    "metadata": result.get("metadata", {})
                })
            
            logger.info(f"[{analysis_id}] Retrieved {len(chunks)} relevant chunks")
            
            return {
                "success": True,
                "chunks": chunks
            }
            
        except Exception as e:
            logger.error(f"Search error: {str(e)}")
            return {
                "success": False,
                "error": f"Search failed: {str(e)}"
            }
    
    def _get_attorney_profiles(self, practice_area: str) -> List[Dict]:
        """Get attorney profiles from database or mock data"""
        
        # In production, query from database
        # For now, return mock data
        all_attorneys = [
            {
                "name": "A.K. Raman",
                "role": "Partner",
                "practice_areas": ["Corporate", "Compliance", "M&A"],
                "experience_years": 18,
                "specializations": ["Regulatory Compliance", "Corporate Governance"],
                "success_rate": 0.94,
                "email": "ak.raman@lawfirm.com"
            },
            {
                "name": "Priya Sharma",
                "role": "Senior Associate",
                "practice_areas": ["Employment", "Litigation"],
                "experience_years": 8,
                "specializations": ["Employee Relations", "Labor Disputes"],
                "success_rate": 0.87,
                "email": "priya.sharma@lawfirm.com"
            },
            {
                "name": "Rajesh Kumar",
                "role": "Partner",
                "practice_areas": ["IP", "Technology", "Compliance"],
                "experience_years": 15,
                "specializations": ["Patent Law", "Tech Compliance"],
                "success_rate": 0.91,
                "email": "rajesh.kumar@lawfirm.com"
            }
        ]
        
        if practice_area == "Any":
            return all_attorneys
        
        return [
            atty for atty in all_attorneys 
            if practice_area in atty.get("practice_areas", [])
        ]
    
    def _perform_llm_analysis(self, company_name: str, practice_area: str,
                             relevant_chunks: List[Dict], 
                             attorney_profiles: List[Dict],
                             analysis_id: str) -> Dict:
        """
        Perform LLM analysis using ONLY retrieved chunks
        NEVER reads raw documents directly
        """
        
        try:
            # Create system prompt
            system_prompt = self.prompt_manager.create_system_prompt()
            
            # Create user prompt with retrieved chunks
            user_prompt = self.prompt_manager.create_rag_user_prompt(
                company_name=company_name,
                practice_area=practice_area,
                retrieved_chunks=relevant_chunks,
                attorney_profiles=attorney_profiles
            )
            
            # Call Azure OpenAI
            response = self.openai_client.analyze_with_rag(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                max_retries=3
            )
            
            if not response["success"]:
                return response
            
            analysis_output = response["data"]
            
            # Validate output structure
            if not self._validate_analysis_output(analysis_output):
                return {
                    "success": False,
                    "error": "Invalid analysis output structure"
                }
            
            return {
                "success": True,
                "analysis": analysis_output
            }
            
        except Exception as e:
            logger.error(f"LLM analysis error: {str(e)}")
            return {
                "success": False,
                "error": f"LLM analysis failed: {str(e)}"
            }
    
    def _validate_analysis_output(self, output: Dict) -> bool:
        """Validate LLM output has all required fields"""
        
        required_fields = [
            "company",
            "practice_area",
            "risks",
            "recommended_attorney",
            "confidence_score"
        ]
        
        for field in required_fields:
            if field not in output:
                return False
        
        if not isinstance(output["risks"], list) or len(output["risks"]) == 0:
            return False
        
        if not isinstance(output["recommended_attorney"], dict):
            return False
        
        return True
    
    def _store_analysis_metadata(self, analysis_id: str, company_name: str,
                                 practice_area: str, document_url: str,
                                 analysis_output: Dict):
        """Store analysis metadata in Cosmos DB (not raw AI output)"""
        
        try:
            metadata = {
                "id": analysis_id,
                "company_name": company_name,
                "practice_area": practice_area,
                "document_url": document_url,
                "analysis_timestamp": datetime.utcnow().isoformat(),
                "risk_count": len(analysis_output.get("risks", [])),
                "recommended_attorney": analysis_output.get("recommended_attorney", {}).get("name"),
                "confidence_score": analysis_output.get("confidence_score", 0)
            }
            
            self.cosmos_manager.store_analysis_metadata(metadata)
            logger.info(f"[{analysis_id}] Metadata stored successfully")
            
        except Exception as e:
            logger.error(f"Cosmos DB storage error: {str(e)}")
            # Don't fail the request if metadata storage fails
    
    def _generate_analysis_id(self, company_name: str) -> str:
        """Generate unique analysis ID"""
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        clean_name = company_name.replace(" ", "-").lower()[:20]
        return f"{clean_name}-{timestamp}"
    
    def _error_response(self, error_code: str, error_message: str) -> Dict:
        """Create standardized error response"""
        return {
            "success": False,
            "error_code": error_code,
            "error": error_message,
            "timestamp": datetime.utcnow().isoformat()
        }


# ============================================================================
# AZURE FUNCTION HTTP TRIGGER
# ============================================================================

def main(req: func.HttpRequest) -> func.HttpResponse:
    """
    Main Azure Function entry point
    
    Accepts multipart/form-data with:
    - company_name: string
    - practice_area: string
    - document: file upload (PDF/DOC/TXT)
    
    Returns JSON with analysis results
    """
    
    logger.info("Legal Intelligence API called")
    
    try:
        # Parse multipart form data
        company_name = req.form.get('company_name')
        practice_area = req.form.get('practice_area')
        
        # Get uploaded file
        document_file = req.files.get('document')
        
        if not document_file:
            return func.HttpResponse(
                body=json.dumps({
                    "success": False,
                    "error": "No document uploaded",
                    "error_code": "MISSING_DOCUMENT"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        filename = document_file.filename
        
        # Process request
        orchestrator = LegalIntelligenceOrchestrator()
        result = orchestrator.process_request(
            company_name=company_name,
            practice_area=practice_area,
            document_file=document_file,
            filename=filename
        )
        
        # Return response
        if result["success"]:
            return func.HttpResponse(
                body=json.dumps(result, indent=2),
                status_code=200,
                mimetype="application/json"
            )
        else:
            return func.HttpResponse(
                body=json.dumps(result),
                status_code=400,
                mimetype="application/json"
            )
        
    except Exception as e:
        logger.error(f"Unhandled error: {str(e)}", exc_info=True)
        return func.HttpResponse(
            body=json.dumps({
                "success": False,
                "error": "Internal server error",
                "error_code": "INTERNAL_ERROR"
            }),
            status_code=500,
            mimetype="application/json"
        )
