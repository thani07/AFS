# ============================================================================
# FILE: shared/prompts.py
# Prompt Templates for RAG-based Legal Analysis
# ============================================================================

import logging
from typing import List, Dict

logger = logging.getLogger(__name__)


class PromptManager:
    """
    Manages prompt templates for legal intelligence system
    
    All prompts are designed for RAG approach where LLM
    analyzes ONLY retrieved chunks, not raw documents
    """
    
    def create_system_prompt(self) -> str:
        """
        System prompt for legal risk analysis
        
        CRITICAL: Emphasizes that LLM should ONLY use provided chunks
        """
        
        return """You are a senior legal risk analyst with 20+ years of experience in a global law firm.

Your task is to analyze legal risks based ONLY on the document excerpts provided to you. You will NOT see full documents - only relevant extracted sections.

Your responsibilities:
1. Identify legal risks from the provided document excerpts
2. Explain each risk in plain English for business stakeholders
3. Reference specific sections from the provided excerpts
4. Match identified risks to attorney expertise
5. Recommend the most suitable attorney
6. Generate a professional outreach email

CRITICAL RULES:
- Use ONLY information from the provided document excerpts
- If information is insufficient, state that clearly
- Do NOT make assumptions beyond the provided content
- Always cite which excerpt/chunk supports each risk
- Be precise and evidence-based

Output Format (JSON):
{
  "company": "Company Name",
  "practice_area": "Practice Area",
  "risks": [
    {
      "risk": "Brief risk statement",
      "explanation": "Plain English explanation",
      "evidence": "Quote or reference from provided excerpts",
      "severity": "High/Medium/Low",
      "chunk_reference": "Chunk ID that supports this risk"
    }
  ],
  "risk_summary": "Overall risk assessment in 2-3 sentences",
  "references": [
    {
      "label": "Source description",
      "chunk_id": "Chunk identifier",
      "relevance": "Why this is relevant"
    }
  ],
  "recommended_attorney": {
    "name": "Attorney Name",
    "role": "Title",
    "reason": "Detailed reasoning including relevant past experience",
    "email": "email@lawfirm.com"
  },
  "email_template": "Professional email draft",
  "confidence_score": 0.85,
  "data_quality_note": "Assessment of available information quality"
}"""

    def create_rag_user_prompt(self, company_name: str, practice_area: str,
                               retrieved_chunks: List[Dict],
                               attorney_profiles: List[Dict]) -> str:
        """
        Create user prompt with retrieved chunks for RAG analysis
        
        Args:
            company_name: Company being analyzed
            practice_area: Legal practice area
            retrieved_chunks: Chunks retrieved from Cognitive Search
            attorney_profiles: Available attorney profiles
            
        Returns:
            Formatted prompt string
        """
        
        # Format retrieved chunks
        chunks_text = self._format_chunks(retrieved_chunks)
        
        # Format attorney profiles
        attorneys_text = self._format_attorneys(attorney_profiles)
        
        prompt = f"""Analyze legal risks for this company based on the provided document excerpts.

COMPANY: {company_name}
PRACTICE AREA FOCUS: {practice_area}

=== DOCUMENT EXCERPTS (Retrieved from company documents) ===
{chunks_text}

=== AVAILABLE ATTORNEYS ===
{attorneys_text}

ANALYSIS INSTRUCTIONS:
1. Review all provided document excerpts carefully
2. Identify 3-7 key legal risks related to {practice_area}
3. For EACH risk identified:
   - State the risk clearly
   - Explain why it matters in plain English
   - Reference the specific excerpt/chunk that evidences this risk
   - Assess severity (High/Medium/Low)
4. Evaluate which attorney's expertise best matches the identified risks
5. Recommend the SINGLE best attorney with detailed reasoning
6. Generate a professional outreach email
7. Provide a confidence score (0.0-1.0) based on:
   - Completeness of provided excerpts
   - Clarity of risk indicators
   - Strength of attorney-risk match
8. If the provided excerpts are insufficient, state what additional information would be needed

Generate the response in the specified JSON format."""
        
        return prompt
    
    def _format_chunks(self, chunks: List[Dict]) -> str:
        """Format retrieved chunks for prompt"""
        
        if not chunks:
            return "[No document excerpts available]"
        
        formatted = []
        for i, chunk in enumerate(chunks, 1):
            content = chunk.get("content", "")
            chunk_id = chunk.get("chunk_id", f"chunk-{i}")
            page = chunk.get("page_number", "N/A")
            doc_name = chunk.get("document_name", "Unknown")
            
            formatted.append(f"""
--- EXCERPT {i} (ID: {chunk_id}) ---
Document: {doc_name}
Page: {page}
Content:
{content}
---""")
        
        return "\n".join(formatted)
    
    def _format_attorneys(self, attorneys: List[Dict]) -> str:
        """Format attorney profiles for prompt"""
        
        if not attorneys:
            return "[No attorneys available]"
        
        formatted = []
        for attorney in attorneys:
            name = attorney.get("name", "Unknown")
            role = attorney.get("role", "Attorney")
            practice_areas = ", ".join(attorney.get("practice_areas", []))
            years = attorney.get("experience_years", 0)
            specializations = ", ".join(attorney.get("specializations", []))
            success_rate = attorney.get("success_rate", 0.0)
            email = attorney.get("email", "")
            
            formatted.append(f"""
Attorney: {name}
Role: {role}
Practice Areas: {practice_areas}
Experience: {years} years
Specializations: {specializations}
Success Rate: {success_rate:.0%}
Email: {email}""")
        
        return "\n".join(formatted)
    
    def create_search_query(self, company_name: str, practice_area: str) -> str:
        """
        Create search query for retrieving relevant chunks
        
        This query is used with Cognitive Search to find relevant
        document sections before sending to LLM
        """
        
        # Build comprehensive search query
        base_terms = [
            company_name,
            practice_area.lower()
        ]
        
        # Add practice area specific terms
        practice_keywords = {
            "Compliance": ["compliance", "regulatory", "audit", "violation", "policy"],
            "Corporate": ["corporate", "governance", "board", "shareholder", "bylaws"],
            "Employment": ["employment", "employee", "labor", "workplace", "termination"],
            "IP": ["intellectual property", "patent", "trademark", "copyright", "infringement"],
            "Litigation": ["litigation", "lawsuit", "dispute", "court", "claim"],
            "M&A": ["merger", "acquisition", "due diligence", "transaction", "deal"],
            "Real Estate": ["real estate", "property", "lease", "title", "zoning"],
            "Tax": ["tax", "taxation", "deduction", "compliance", "revenue"]
        }
        
        keywords = practice_keywords.get(practice_area, [])
        
        # Combine into search query
        query_parts = base_terms + keywords[:3]  # Limit to avoid too broad query
        search_query = " ".join(query_parts)
        
        return search_query
