# Complete Deployment & Testing Guide
# RAG-Based Legal Intelligence System

## 📋 Table of Contents
1. [Project Structure](#project-structure)
2. [Prerequisites](#prerequisites)
3. [Azure Resource Setup](#azure-resource-setup)
4. [Local Development](#local-development)
5. [Deployment to Azure](#deployment-to-azure)
6. [Testing](#testing)
7. [Troubleshooting](#troubleshooting)

---

## 📁 Project Structure

```
legal-ai-function/
├── analyze_company/
│   ├── __init__.py           # Main Azure Function endpoint
│   └── function.json          # Function bindings configuration
├── shared/
│   ├── __init__.py
│   ├── openai_client.py       # Azure OpenAI with RAG support
│   ├── search_client.py       # Cognitive Search + Vector Search
│   ├── blob_loader.py         # Blob Storage document upload
│   ├── cosmos_store.py        # Cosmos DB metadata storage
│   └── prompts.py             # RAG prompt templates
├── requirements.txt           # Python dependencies
├── host.json                  # Azure Functions host config
├── local.settings.json        # Local development settings
├── .env.example               # Environment variables template
├── .gitignore                 # Git ignore rules
└── README.md                  # This file
```

---

## ✅ Prerequisites

### Local Development Tools
- Python 3.9 or higher
- Azure Functions Core Tools v4
- Azure CLI
- Visual Studio Code (recommended)
- Postman or curl for API testing

### Azure Subscription
- Active Azure subscription
- Contributor or Owner access
- Resource group creation permissions

### Install Required Tools

```bash
# Install Azure Functions Core Tools (Windows)
npm install -g azure-functions-core-tools@4 --unsafe-perm true

# Install Azure Functions Core Tools (macOS)
brew tap azure/functions
brew install azure-functions-core-tools@4

# Install Azure CLI
# Windows: Download from https://aka.ms/installazurecliwindows
# macOS: brew install azure-cli
# Linux: curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash

# Verify installations
func --version
az --version
python --version
```

---

## 🚀 Azure Resource Setup

### Step 1: Login to Azure

```bash
az login
az account set --subscription "Your-Subscription-Name"
```

### Step 2: Create Resource Group

```bash
RESOURCE_GROUP="legal-intelligence-rg"
LOCATION="eastus"

az group create \
  --name $RESOURCE_GROUP \
  --location $LOCATION
```

### Step 3: Create Storage Account (for Blob Storage & Functions)

```bash
STORAGE_ACCOUNT="legalaistorage$(date +%s)"

az storage account create \
  --name $STORAGE_ACCOUNT \
  --resource-group $RESOURCE_GROUP \
  --location $LOCATION \
  --sku Standard_LRS \
  --kind StorageV2

# Create blob container
az storage container create \
  --name legal-documents \
  --account-name $STORAGE_ACCOUNT \
  --auth-mode login
```

### Step 4: Create Azure OpenAI Resource

```bash
OPENAI_NAME="legal-ai-openai"

az cognitiveservices account create \
  --name $OPENAI_NAME \
  --resource-group $RESOURCE_GROUP \
  --kind OpenAI \
  --sku S0 \
  --location eastus

# Deploy GPT-4 model
az cognitiveservices account deployment create \
  --name $OPENAI_NAME \
  --resource-group $RESOURCE_GROUP \
  --deployment-name gpt-4 \
  --model-name gpt-4 \
  --model-version "turbo-2024-04-09" \
  --model-format OpenAI \
  --sku-capacity 10 \
  --sku-name "Standard"

# Deploy Embedding model
az cognitiveservices account deployment create \
  --name $OPENAI_NAME \
  --resource-group $RESOURCE_GROUP \
  --deployment-name text-embedding-ada-002 \
  --model-name text-embedding-ada-002 \
  --model-version "2" \
  --model-format OpenAI \
  --sku-capacity 10 \
  --sku-name "Standard"
```

### Step 5: Create Azure Cognitive Search

```bash
SEARCH_NAME="legal-ai-search"

az search service create \
  --name $SEARCH_NAME \
  --resource-group $RESOURCE_GROUP \
  --sku standard \
  --location $LOCATION \
  --partition-count 1 \
  --replica-count 1
```

### Step 6: Create Cosmos DB (Optional - for metadata)

```bash
COSMOS_ACCOUNT="legal-ai-cosmos"

az cosmosdb create \
  --name $COSMOS_ACCOUNT \
  --resource-group $RESOURCE_GROUP \
  --default-consistency-level Session \
  --locations regionName=$LOCATION

# Create database
az cosmosdb sql database create \
  --account-name $COSMOS_ACCOUNT \
  --resource-group $RESOURCE_GROUP \
  --name legal-intelligence

# Create container
az cosmosdb sql container create \
  --account-name $COSMOS_ACCOUNT \
  --resource-group $RESOURCE_GROUP \
  --database-name legal-intelligence \
  --name analysis-metadata \
  --partition-key-path "/company_name" \
  --throughput 400
```

### Step 7: Create Azure Function App

```bash
FUNCTION_APP="legal-intelligence-func"

az functionapp create \
  --resource-group $RESOURCE_GROUP \
  --consumption-plan-location $LOCATION \
  --runtime python \
  --runtime-version 3.9 \
  --functions-version 4 \
  --name $FUNCTION_APP \
  --storage-account $STORAGE_ACCOUNT \
  --os-type Linux
```

### Step 8: Get Connection Strings and Keys

```bash
# Storage connection string
STORAGE_CONN=$(az storage account show-connection-string \
  --name $STORAGE_ACCOUNT \
  --resource-group $RESOURCE_GROUP \
  --query connectionString -o tsv)

# OpenAI key and endpoint
OPENAI_KEY=$(az cognitiveservices account keys list \
  --name $OPENAI_NAME \
  --resource-group $RESOURCE_GROUP \
  --query key1 -o tsv)

OPENAI_ENDPOINT=$(az cognitiveservices account show \
  --name $OPENAI_NAME \
  --resource-group $RESOURCE_GROUP \
  --query properties.endpoint -o tsv)

# Search key and endpoint
SEARCH_KEY=$(az search admin-key show \
  --service-name $SEARCH_NAME \
  --resource-group $RESOURCE_GROUP \
  --query primaryKey -o tsv)

SEARCH_ENDPOINT="https://${SEARCH_NAME}.search.windows.net"

# Cosmos key and endpoint
COSMOS_KEY=$(az cosmosdb keys list \
  --name $COSMOS_ACCOUNT \
  --resource-group $RESOURCE_GROUP \
  --query primaryMasterKey -o tsv)

COSMOS_ENDPOINT="https://${COSMOS_ACCOUNT}.documents.azure.com:443/"

echo "Storage: $STORAGE_CONN"
echo "OpenAI Endpoint: $OPENAI_ENDPOINT"
echo "OpenAI Key: $OPENAI_KEY"
echo "Search Endpoint: $SEARCH_ENDPOINT"
echo "Search Key: $SEARCH_KEY"
echo "Cosmos Endpoint: $COSMOS_ENDPOINT"
echo "Cosmos Key: $COSMOS_KEY"
```

---

## 💻 Local Development

### Step 1: Clone and Setup Project

```bash
# Create project directory
mkdir legal-ai-function
cd legal-ai-function

# Initialize Azure Functions project
func init . --python

# Create function
func new --name analyze_company --template "HTTP trigger" --authlevel "function"

# Install dependencies
pip install -r requirements.txt
```

### Step 2: Configure Local Settings

Create `local.settings.json`:

```json
{
  "IsEncrypted": false,
  "Values": {
    "AzureWebJobsStorage": "UseDevelopmentStorage=true",
    "FUNCTIONS_WORKER_RUNTIME": "python",
    
    "AZURE_OPENAI_ENDPOINT": "https://your-openai-resource.openai.azure.com/",
    "AZURE_OPENAI_KEY": "your-key",
    "AZURE_OPENAI_DEPLOYMENT": "gpt-4",
    "AZURE_OPENAI_EMBEDDING_DEPLOYMENT": "text-embedding-ada-002",
    
    "AZURE_STORAGE_CONNECTION_STRING": "your-storage-connection-string",
    "BLOB_CONTAINER_NAME": "legal-documents",
    
    "AZURE_SEARCH_ENDPOINT": "https://your-search.search.windows.net",
    "AZURE_SEARCH_KEY": "your-search-key",
    "AZURE_SEARCH_INDEX": "legal-documents-index",
    
    "COSMOS_ENDPOINT": "https://your-cosmos.documents.azure.com:443/",
    "COSMOS_KEY": "your-cosmos-key",
    "COSMOS_DATABASE": "legal-intelligence",
    "COSMOS_CONTAINER": "analysis-metadata"
  }
}
```

### Step 3: Run Locally

```bash
# Start Azure Functions locally
func start

# Function will be available at:
# http://localhost:7071/api/analyze-legal-risk
```

### Step 4: Test Locally with curl

```bash
# Create a test request
curl -X POST http://localhost:7071/api/analyze-legal-risk \
  -F "company_name=Acme Manufacturing" \
  -F "practice_area=Compliance" \
  -F "document=@/path/to/test-document.pdf"
```

---

## 🌐 Deployment to Azure

### Step 1: Configure Function App Settings

```bash
FUNCTION_APP="legal-intelligence-func"
RESOURCE_GROUP="legal-intelligence-rg"

# Set all environment variables
az functionapp config appsettings set \
  --name $FUNCTION_APP \
  --resource-group $RESOURCE_GROUP \
  --settings \
    AZURE_OPENAI_ENDPOINT="$OPENAI_ENDPOINT" \
    AZURE_OPENAI_KEY="$OPENAI_KEY" \
    AZURE_OPENAI_DEPLOYMENT="gpt-4" \
    AZURE_OPENAI_EMBEDDING_DEPLOYMENT="text-embedding-ada-002" \
    AZURE_STORAGE_CONNECTION_STRING="$STORAGE_CONN" \
    BLOB_CONTAINER_NAME="legal-documents" \
    AZURE_SEARCH_ENDPOINT="$SEARCH_ENDPOINT" \
    AZURE_SEARCH_KEY="$SEARCH_KEY" \
    AZURE_SEARCH_INDEX="legal-documents-index" \
    COSMOS_ENDPOINT="$COSMOS_ENDPOINT" \
    COSMOS_KEY="$COSMOS_KEY" \
    COSMOS_DATABASE="legal-intelligence" \
    COSMOS_CONTAINER="analysis-metadata"
```

### Step 2: Deploy Function App

```bash
# Deploy from local directory
func azure functionapp publish $FUNCTION_APP

# Or deploy using Azure CLI
az functionapp deployment source config-zip \
  --resource-group $RESOURCE_GROUP \
  --name $FUNCTION_APP \
  --src function-app.zip
```

### Step 3: Get Function URL

```bash
FUNCTION_URL=$(az functionapp function show \
  --name $FUNCTION_APP \
  --function-name analyze_company \
  --resource-group $RESOURCE_GROUP \
  --query invokeUrlTemplate -o tsv)

echo "Function URL: $FUNCTION_URL"
```

---

## 🧪 Testing

### Test 1: Basic Functionality Test

```bash
# Test with sample document
curl -X POST "https://$FUNCTION_APP.azurewebsites.net/api/analyze-legal-risk?code=YOUR_FUNCTION_KEY" \
  -F "company_name=Test Corporation" \
  -F "practice_area=Compliance" \
  -F "document=@sample-compliance-doc.pdf"
```

### Test 2: Verify Blob Upload

```bash
# List blobs in container
az storage blob list \
  --account-name $STORAGE_ACCOUNT \
  --container-name legal-documents \
  --auth-mode login \
  --output table
```

### Test 3: Verify Search Index

```bash
# Check indexer status
az search indexer show \
  --service-name $SEARCH_NAME \
  --resource-group $RESOURCE_GROUP \
  --name legal-documents-index-indexer
```

### Test 4: End-to-End Integration Test

```python
import requests

url = "https://legal-intelligence-func.azurewebsites.net/api/analyze-legal-risk"
headers = {"x-functions-key": "YOUR_FUNCTION_KEY"}

files = {
    "document": ("test-doc.pdf", open("test-doc.pdf", "rb"), "application/pdf")
}

data = {
    "company_name": "Acme Manufacturing",
    "practice_area": "Compliance"
}

response = requests.post(url, headers=headers, files=files, data=data)
print(response.json())
```

---

## 🔧 Troubleshooting

### Issue: "Document not indexed" timeout

**Solution:**
- Check indexer status: `az search indexer show`
- Manually trigger indexer: `az search indexer run`
- Increase timeout in code (currently 60 seconds)

### Issue: "Blob upload failed"

**Solution:**
- Verify storage connection string
- Check container exists: `az storage container show`
- Verify file size (< 100MB recommended)

### Issue: "LLM analysis failed"

**Solution:**
- Check OpenAI deployment name
- Verify API key
- Check token limits (max 2500 tokens)
- Review logs: `az functionapp log tail`

### Issue: "No relevant chunks found"

**Solution:**
- Wait longer for indexing (5-10 minutes)
- Check search query in logs
- Verify document content is text-based (not scanned images)

### Viewing Logs

```bash
# Stream function logs
az functionapp log tail \
  --name $FUNCTION_APP \
  --resource-group $RESOURCE_GROUP

# View Application Insights
az monitor app-insights component show \
  --app $FUNCTION_APP \
  --resource-group $RESOURCE_GROUP
```

---

## 📊 Monitoring & Maintenance

### Enable Application Insights

```bash
# Create Application Insights
az monitor app-insights component create \
  --app legal-intelligence-insights \
  --location $LOCATION \
  --resource-group $RESOURCE_GROUP

# Link to Function App
INSIGHTS_KEY=$(az monitor app-insights component show \
  --app legal-intelligence-insights \
  --resource-group $RESOURCE_GROUP \
  --query instrumentationKey -o tsv)

az functionapp config appsettings set \
  --name $FUNCTION_APP \
  --resource-group $RESOURCE_GROUP \
  --settings APPINSIGHTS_INSTRUMENTATIONKEY=$INSIGHTS_KEY
```

### Set Up Alerts

```bash
# Create alert for function failures
az monitor metrics alert create \
  --name function-failure-alert \
  --resource-group $RESOURCE_GROUP \
  --scopes "/subscriptions/YOUR_SUB_ID/resourceGroups/$RESOURCE_GROUP/providers/Microsoft.Web/sites/$FUNCTION_APP" \
  --condition "count FunctionExecutionCount > 10" \
  --description "Alert when function fails more than 10 times"
```

---

## 🔒 Security Best Practices

1. **Use Managed Identities** instead of keys where possible
2. **Store secrets in Azure Key Vault**
3. **Enable HTTPS only**
4. **Configure CORS appropriately**
5. **Implement rate limiting**
6. **Regular security audits**
7. **Keep dependencies updated**

---

## 💰 Cost Optimization

- Use consumption plan for Functions (pay-per-execution)
- Monitor Azure OpenAI token usage
- Set up budgets and alerts
- Archive old documents to cool/archive tier
- Scale Cosmos DB RUs based on usage

---

## 📞 Support

For issues or questions:
- Review logs in Application Insights
- Check Azure status: https://status.azure.com
- Azure support tickets
- Community forums

---

**Last Updated:** December 2024
**Version:** 1.0.0
