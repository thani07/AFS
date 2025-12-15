# ============================================================================
# FILE: shared/openai_client.py
# Azure OpenAI Client for RAG Analysis
# ============================================================================

import os
import logging
import json
from typing import Dict, List, Optional
from openai import AzureOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)


class AzureOpenAIClient:
    """
    Manages Azure OpenAI operations for RAG pipeline
    
    Features:
    - Generate embeddings for vector search
    - Perform RAG-based analysis with GPT-4
    - Structured JSON output
    - Automatic retry logic
    - Token management
    """
    
    def __init__(self):
        # Get configuration from environment
        self.endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        self.api_key = os.getenv("AZURE_OPENAI_KEY")
        self.deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4")
        self.embedding_deployment = os.getenv(
            "AZURE_OPENAI_EMBEDDING_DEPLOYMENT",
            "text-embedding-ada-002"
        )
        
        if not self.endpoint or not self.api_key:
            raise ValueError("Azure OpenAI configuration missing")
        
        # Initialize OpenAI client
        self.client = AzureOpenAI(
            azure_endpoint=self.endpoint,
            api_key=self.api_key,
            api_version="2024-02-15-preview"
        )
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10)
    )
    def generate_embedding(self, text: str) -> List[float]:
        """
        Generate embedding vector for text
        
        Args:
            text: Input text to embed
            
        Returns:
            List of floats representing the embedding
        """
        
        try:
            # Clean and truncate text if needed
            clean_text = text.strip()
            if len(clean_text) > 8000:  # Token limit safety
                clean_text = clean_text[:8000]
            
            response = self.client.embeddings.create(
                input=clean_text,
                model=self.embedding_deployment
            )
            
            embedding = response.data[0].embedding
            logger.info(f"Generated embedding of dimension {len(embedding)}")
            
            return embedding
            
        except Exception as e:
            logger.error(f"Embedding generation error: {str(e)}")
            raise
    
    def analyze_with_rag(self, system_prompt: str, user_prompt: str,
                        max_retries: int = 3) -> Dict:
        """
        Perform RAG-based analysis using GPT-4
        
        Args:
            system_prompt: System instruction prompt
            user_prompt: User prompt with retrieved chunks
            max_retries: Maximum retry attempts for valid JSON
            
        Returns:
            Dict with success status and analysis data
        """
        
        for attempt in range(max_retries):
            try:
                logger.info(f"LLM analysis attempt {attempt + 1}/{max_retries}")
                
                # Call GPT-4
                response = self.client.chat.completions.create(
                    model=self.deployment,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=0.3,  # Lower temperature for more consistent output
                    max_tokens=2500,
                    response_format={"type": "json_object"}  # Force JSON output
                )
                
                # Extract response
                content = response.choices[0].message.content
                
                # Parse JSON
                try:
                    analysis_data = json.loads(content)
                    
                    # Validate required fields
                    if self._validate_response(analysis_data):
                        logger.info("LLM analysis successful")
                        return {
                            "success": True,
                            "data": analysis_data,
                            "usage": {
                                "prompt_tokens": response.usage.prompt_tokens,
                                "completion_tokens": response.usage.completion_tokens,
                                "total_tokens": response.usage.total_tokens
                            }
                        }
                    else:
                        logger.warning(f"Invalid response structure (attempt {attempt + 1})")
                        if attempt == max_retries - 1:
                            return {
                                "success": False,
                                "error": "Invalid response structure after all retries"
                            }
                        continue
                        
                except json.JSONDecodeError as e:
                    logger.error(f"JSON parsing error: {str(e)}")
                    if attempt == max_retries - 1:
                        return {
                            "success": False,
                            "error": f"Failed to parse JSON response: {str(e)}"
                        }
                    continue
                
            except Exception as e:
                logger.error(f"LLM call error: {str(e)}")
                if attempt == max_retries - 1:
                    return {
                        "success": False,
                        "error": f"LLM analysis failed: {str(e)}"
                    }
                continue
        
        return {
            "success": False,
            "error": "Max retries exceeded"
        }
    
    def _validate_response(self, data: Dict) -> bool:
        """
        Validate that response has all required fields
        
        Args:
            data: Parsed JSON response
            
        Returns:
            True if valid, False otherwise
        """
        
        required_fields = [
            "company",
            "practice_area",
            "risks",
            "recommended_attorney",
            "confidence_score"
        ]
        
        # Check top-level fields
        for field in required_fields:
            if field not in data:
                logger.warning(f"Missing required field: {field}")
                return False
        
        # Validate risks is a non-empty list
        if not isinstance(data["risks"], list) or len(data["risks"]) == 0:
            logger.warning("Risks must be a non-empty list")
            return False
        
        # Validate each risk has required fields
        risk_fields = ["risk", "explanation", "severity"]
        for risk in data["risks"]:
            for field in risk_fields:
                if field not in risk:
                    logger.warning(f"Risk missing field: {field}")
                    return False
        
        # Validate recommended_attorney is a dict
        if not isinstance(data["recommended_attorney"], dict):
            logger.warning("Recommended attorney must be a dictionary")
            return False
        
        attorney_fields = ["name", "role", "reason"]
        for field in attorney_fields:
            if field not in data["recommended_attorney"]:
                logger.warning(f"Attorney missing field: {field}")
                return False
        
        # Validate confidence_score is a number
        if not isinstance(data["confidence_score"], (int, float)):
            logger.warning("Confidence score must be a number")
            return False
        
        return True
    
    def summarize_text(self, text: str, max_length: int = 200) -> str:
        """
        Generate a concise summary of text
        
        Args:
            text: Text to summarize
            max_length: Maximum summary length
            
        Returns:
            Summary string
        """
        
        try:
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a concise summarization assistant."
                    },
                    {
                        "role": "user",
                        "content": f"Summarize the following text in {max_length} words or less:\n\n{text}"
                    }
                ],
                temperature=0.3,
                max_tokens=500
            )
            
            summary = response.choices[0].message.content.strip()
            return summary
            
        except Exception as e:
            logger.error(f"Summarization error: {str(e)}")
            return text[:max_length] + "..."
    
    def extract_key_points(self, text: str, num_points: int = 5) -> List[str]:
        """
        Extract key points from text
        
        Args:
            text: Input text
            num_points: Number of key points to extract
            
        Returns:
            List of key points
        """
        
        try:
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {
                        "role": "system",
                        "content": "You extract key points from text in a structured format."
                    },
                    {
                        "role": "user",
                        "content": f"Extract {num_points} key points from this text. Return as JSON array:\n\n{text}"
                    }
                ],
                temperature=0.3,
                max_tokens=500,
                response_format={"type": "json_object"}
            )
            
            content = response.choices[0].message.content
            data = json.loads(content)
            
            # Extract points from various possible structures
            if "points" in data:
                return data["points"][:num_points]
            elif "key_points" in data:
                return data["key_points"][:num_points]
            elif isinstance(data, list):
                return data[:num_points]
            else:
                return [str(v) for v in data.values()][:num_points]
                
        except Exception as e:
            logger.error(f"Key point extraction error: {str(e)}")
            return []
    
    def estimate_tokens(self, text: str) -> int:
        """
        Rough estimation of token count
        
        Args:
            text: Input text
            
        Returns:
            Estimated token count
        """
        
        # Rough estimation: 1 token ≈ 4 characters
        return len(text) // 4
