# Legal Intelligence System - RAG-Based Backend

## 🎯 Overview

This is a production-grade RAG (Retrieval-Augmented Generation) system for legal risk analysis. The system accepts document uploads, processes them through a complete RAG pipeline, and provides AI-powered legal risk assessments with attorney recommendations.

## 🔄 Complete RAG Workflow

```
USER REQUEST (company_name + practice_area + document)
    ↓
┌─────────────────────────────────────────────────────────┐
│  STEP 1: INPUT VALIDATION                               │
│  • Validate company name                                │
│  • Validate practice area                               │
│  • Validate file type (PDF/DOC/TXT)                     │
└─────────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────────┐
│  STEP 2: BLOB STORAGE UPLOAD                            │
│  • Upload document to Azure Blob Storage                │
│  • Attach metadata (company, practice area, timestamp)  │
│  • Generate unique blob path                            │
│  • Return blob URL for tracking                         │
└─────────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────────┐
│  STEP 3: COGNITIVE SEARCH INDEXING                      │
│  • Trigger Azure Cognitive Search indexer               │
│  • Indexer automatically:                               │
│    - Reads document from Blob Storage                   │
│    - Extracts text content                              │
│    - Splits into chunks (overlapping windows)           │
│    - Generates embeddings using OpenAI ada-002          │
│    - Stores in vector search index                      │
│  • Wait/poll for indexing completion (60s timeout)      │
└─────────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────────┐
│  STEP 4: VECTOR + SEMANTIC SEARCH                       │
│  • Create search query from company + practice area     │
│  • Generate query embedding                             │
│  • Perform hybrid search:                               │
│    - Vector similarity search                           │
│    - Semantic search                                    │
│    - Apply filters (company_name)                       │
│  • Retrieve top-k relevant chunks (default: 10)         │
└─────────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────────┐
│  STEP 5: ATTORNEY PROFILE RETRIEVAL                     │
│  • Query attorney database                              │
│  • Filter by practice area                              │
│  • Include expertise and past matters                   │
└─────────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────────┐
│  STEP 6: LLM ANALYSIS (RAG CORE)                        │
│  • Create system prompt (legal analyst persona)         │
│  • Create user prompt with:                             │
│    - Retrieved document chunks ONLY                     │
│    - Attorney profiles                                  │
│    - Company and practice area context                  │
│  • Call Azure OpenAI GPT-4                              │
│  • LLM analyzes ONLY the provided chunks                │
│  • Generate structured JSON output:                     │
│    - Identified risks                                   │
│    - Risk explanations                                  │
│    - Evidence from chunks                               │
│    - Attorney recommendation                            │
│    - Email template                                     │
│    - Confidence score                                   │
└─────────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────────┐
│  STEP 7: RESPONSE VALIDATION                            │
│  • Validate JSON structure                              │
│  • Verify all required fields present                   │
│  • Retry if invalid (max 3 attempts)                    │
└─────────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────────┐
│  STEP 8: METADATA STORAGE                               │
│  • Store analysis metadata in Cosmos DB                 │
│  • Track: analysis_id, timestamp, confidence, etc.      │
│  • NOT storing full AI response (too large)             │
└─────────────────────────────────────────────────────────┘
    ↓
RETURN STRUCTURED JSON RESPONSE TO USER
```

## 🔑 Key Features

### ✅ What This System DOES

1. **Document Upload & Storage**
   - Accepts PDF, DOC, DOCX, TXT files
   - Stores in Azure Blob Storage with metadata
   - Organizes by company/date hierarchy

2. **Automatic Indexing**
   - Azure Cognitive Search indexer runs automatically
   - Chunks documents into overlapping segments
   - Generates vector embeddings (OpenAI ada-002)
   - Enables hybrid vector + semantic search

3. **RAG-Based Analysis**
   - Retrieves ONLY relevant document chunks
   - LLM never sees full raw documents
   - Reduces token usage and improves accuracy
   - Provides evidence-based risk assessment

4. **Structured Output**
   - JSON format for easy integration
   - Includes risk areas, explanations, references
   - Attorney recommendation with reasoning
   - Professional email template
   - Confidence score

5. **Metadata Tracking**
   - Cosmos DB stores analysis history
   - Query past analyses by company
   - Usage statistics and analytics

### ❌ What This System DOES NOT Do

1. **Does NOT send raw documents to LLM**
   - Only sends retrieved relevant chunks
   - Reduces costs and token usage
   - Improves response quality

2. **Does NOT store full AI responses**
   - Only metadata stored in Cosmos DB
   - Prevents database bloat
   - GDPR/compliance friendly

3. **Does NOT process images directly**
   - Text-based documents only
   - OCR preprocessing required for scanned PDFs

## 📁 Project Structure

```
legal-ai-function/
├── analyze_company/
│   ├── __init__.py              # Main Azure Function endpoint
│   │                            # Handles file upload, orchestrates workflow
│   └── function.json            # Function configuration
│
├── shared/
│   ├── blob_loader.py           # Blob Storage Manager
│   │                            # - Upload documents with metadata
│   │                            # - Generate SAS URLs
│   │                            # - Manage document lifecycle
│   │
│   ├── search_client.py         # Cognitive Search Manager
│   │                            # - Create/manage search index
│   │                            # - Configure indexer + data source
│   │                            # - Hybrid vector + semantic search
│   │                            # - Wait for indexing completion
│   │
│   ├── openai_client.py         # Azure OpenAI Client
│   │                            # - Generate embeddings
│   │                            # - Perform RAG analysis
│   │                            # - Structured JSON output
│   │                            # - Retry logic
│   │
│   ├── cosmos_store.py          # Cosmos DB Manager
│   │                            # - Store analysis metadata
│   │                            # - Query analysis history
│   │                            # - Usage statistics
│   │
│   └── prompts.py               # Prompt Templates
│                                # - System prompts
│                                # - RAG user prompts
│                                # - Search query generation
│
├── requirements.txt             # Python dependencies
├── host.json                    # Function app configuration
├── local.settings.json          # Local development settings
└── README.md                    # This file
```

## 🚀 Quick Start

### Prerequisites
- Python 3.9+
- Azure subscription
- Azure CLI
- Azure Functions Core Tools

### Local Development

1. **Clone and setup:**
```bash
git clone <repository-url>
cd legal-ai-function
pip install -r requirements.txt
```

2. **Configure settings:**
```bash
cp .env.example local.settings.json
# Edit local.settings.json with your Azure credentials
```

3. **Run locally:**
```bash
func start
```

4. **Test with curl:**
```bash
curl -X POST http://localhost:7071/api/analyze-legal-risk \
  -F "company_name=Acme Corp" \
  -F "practice_area=Compliance" \
  -F "document=@test-document.pdf"
```

### Azure Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for complete deployment instructions.

Quick deploy:
```bash
func azure functionapp publish <function-app-name>
```

## 📊 API Reference

### Endpoint
`POST /api/analyze-legal-risk`

### Request (multipart/form-data)

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| company_name | string | Yes | Company to analyze |
| practice_area | string | Yes | Legal practice area |
| document | file | Yes | PDF/DOC/TXT document |

### Practice Areas
- Any
- Compliance
- Corporate
- Employment
- IP
- Litigation
- M&A
- Real Estate
- Tax

### Response (JSON)

```json
{
  "success": true,
  "analysis_id": "acme-corp-20241215120000",
  "data": {
    "company": "Acme Corp",
    "practice_area": "Compliance",
    "risks": [
      {
        "risk": "Regulatory compliance gap",
        "explanation": "Plain English explanation",
        "evidence": "Quote from document chunk",
        "severity": "High",
        "chunk_reference": "chunk-id-123"
      }
    ],
    "risk_summary": "Overall assessment",
    "references": [
      {
        "label": "Source description",
        "chunk_id": "chunk-123",
        "relevance": "Why relevant"
      }
    ],
    "recommended_attorney": {
      "name": "A.K. Raman",
      "role": "Partner, Corporate",
      "reason": "Detailed reasoning",
      "email": "ak.raman@lawfirm.com"
    },
    "email_template": "Professional email draft",
    "confidence_score": 0.92,
    "data_quality_note": "Assessment note"
  },
  "document_url": "https://storage.blob.core.windows.net/...",
  "timestamp": "2024-12-15T12:00:00Z"
}
```

### Error Response

```json
{
  "success": false,
  "error_code": "VALIDATION_ERROR",
  "error": "Detailed error message",
  "timestamp": "2024-12-15T12:00:00Z"
}
```

## 🔍 How RAG Works in This System

### Traditional Approach (❌ Not Used)
```
Document → LLM → Analysis
```
**Problems:**
- Expensive (high token usage)
- Token limits (documents too large)
- Unfocused (LLM sees irrelevant content)

### RAG Approach (✅ Used)
```
Document → Storage → Indexing → Chunking → Embeddings
                                               ↓
Query → Embedding → Vector Search → Top Chunks → LLM → Analysis
```

**Benefits:**
- Cost effective (only relevant chunks)
- Scalable (unlimited document size)
- Accurate (focused on relevant content)
- Fast (parallel processing)

## 🏗️ Architecture Decisions

### Why Blob Storage?
- Durable document storage
- Integrates with Cognitive Search
- Cost-effective for large files
- Supports SAS URLs for secure access

### Why Cognitive Search?
- Built-in text extraction
- Automatic chunking
- Vector embeddings generation
- Hybrid search (vector + semantic)
- No custom chunking code needed

### Why Cosmos DB?
- Global distribution
- Low latency
- Flexible schema
- SQL-like queries
- Only for metadata (not full responses)

### Why Not Store Full AI Responses?
- Large JSON payloads (expensive)
- Regenerate on demand (always fresh)
- GDPR compliance (minimal data retention)
- Cost optimization

## 🔐 Security & Compliance

### Data Protection
- Documents encrypted at rest (Blob Storage)
- TLS 1.2+ for data in transit
- Managed identities where possible
- Secrets in Azure Key Vault

### Access Control
- Azure AD authentication
- Function keys for API access
- RBAC on all resources
- Network security groups

### Compliance
- GDPR-friendly (minimal retention)
- Audit logging enabled
- Data residency controls
- Regular security scans

## 📈 Performance & Scalability

### Current Limits
- Document size: < 100MB
- Indexing timeout: 60 seconds
- Concurrent requests: 100
- Function timeout: 10 minutes

### Scaling Options
- Increase Function App instances
- Scale Cognitive Search replicas
- Increase Cosmos DB throughput
- Implement caching layer

## 💰 Cost Optimization

### Monthly Estimates (USD)
- Azure Functions: $20-50 (consumption plan)
- Azure OpenAI: $100-500 (based on usage)
- Cognitive Search: $250-500 (Standard tier)
- Blob Storage: $10-30 (hot tier)
- Cosmos DB: $25-100 (400 RU/s)

**Total: ~$400-1200/month**

### Optimization Tips
- Use consumption plan for Functions
- Monitor OpenAI token usage
- Archive old documents to cool tier
- Scale Cosmos DB based on traffic
- Implement request caching

## 🧪 Testing

### Unit Tests
```bash
pytest tests/unit/
```

### Integration Tests
```bash
pytest tests/integration/
```

### Load Testing
```bash
# Using Azure Load Testing
az load test create --test-id legal-ai-load-test
```

## 📝 Monitoring & Logging

### Application Insights
- Request tracing
- Performance metrics
- Exception tracking
- Custom events

### Log Queries
```kusto
// Failed requests
traces
| where severityLevel >= 3
| order by timestamp desc

// Average response time
requests
| summarize avg(duration) by bin(timestamp, 1h)
```

## 🐛 Troubleshooting

### Common Issues

**Issue: Indexing timeout**
- Solution: Increase timeout or use eventual consistency
- Check indexer status: `az search indexer show`

**Issue: No relevant chunks**
- Solution: Improve search query or wait for indexing
- Verify document content is searchable

**Issue: High OpenAI costs**
- Solution: Reduce chunk count or implement caching
- Monitor token usage in Application Insights

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for more details.

## 📚 Additional Resources

- [Azure Functions Documentation](https://docs.microsoft.com/azure/azure-functions/)
- [Azure OpenAI Documentation](https://docs.microsoft.com/azure/cognitive-services/openai/)
- [Azure Cognitive Search Documentation](https://docs.microsoft.com/azure/search/)
- [RAG Best Practices](https://learn.microsoft.com/en-us/azure/architecture/ai-ml/architecture/rag-solution)

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## 📄 License

MIT License - see LICENSE file for details

## 👥 Support

For questions or issues:
- Create an issue in GitHub
- Email: support@yourfirm.com
- Slack: #legal-ai-support

---

**Version:** 1.0.0  
**Last Updated:** December 2024  
**Maintained by:** Legal Intelligence Team