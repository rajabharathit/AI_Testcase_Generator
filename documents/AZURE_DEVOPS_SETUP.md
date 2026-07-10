# Azure DevOps Test Case Extractor - Setup Guide

## Overview

This application extracts test cases from Azure DevOps Test Plans and stores them in:
- **Excel** - For manual review and sharing
- **ChromaDB** - For AI-based search and analysis (ready for your colleague's AI implementation)

---

## Prerequisites

1. **Azure DevOps Account** with access to Test Plans
2. **Personal Access Token (PAT)** with Test Management permissions
3. **Python 3.8+** installed

---

## Setup Instructions

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Azure DevOps Credentials

The `.env` file already contains your Azure DevOps configuration:

```env
AZURE_DEVOPS_ORG=ashleyfurniture
AZURE_DEVOPS_PROJECT=Modern Ashley Retail Systems
AZURE_DEVOPS_PAT=your_personal_access_token
```

✅ **Already configured** - No changes needed!

### 3. Run the Application

```bash
streamlit run app_azure.py
```

---

## How to Use

### Step 1: Enter Test Plan ID

1. Open the application in your browser
2. Enter the **Azure Test Plan ID** (e.g., `1114820`,)
3. Click **"🔍 Fetch Test Cases"**

### Step 2: Export or Store

**Option A: Export to Excel**
- Click **"📥 Export to Excel"**
- Download the Excel file with all test cases and steps
- Format: Test Case ID, Title, State, Priority, Assigned To, Step #, Action, Expected Result

**Option B: Store in ChromaDB**
- Click **"💾 Store in ChromaDB"**
- Test cases will be stored with embeddings for AI-based retrieval
- Ready for your colleague to implement AI search and analysis

---

## What Gets Extracted

For each Test Plan, the system automatically:
1. ✅ Finds all Test Suites in the Plan
2. ✅ Extracts all Test Cases from all Suites (no duplicates)
3. ✅ Gets test steps with:
   - Step number (1, 2, 3...)
   - Action
   - Expected Result
4. ✅ Includes metadata:
   - Test Case ID
   - Title
   - State (Design, Ready, etc.)
   - Priority
   - Assigned To

---

## Excel Format

The Excel file contains:
- **Test Case ID** - Azure DevOps work item ID
- **Title** - Test case title
- **State** - Current state
- **Priority** - Priority level
- **Assigned To** - Assignee name
- **Step #** - Step number (1, 2, 3...)
- **Action** - What to do
- **Expected Result** - Expected outcome

**Blank rows** are inserted between test cases for readability.

---

## ChromaDB Storage

### What is ChromaDB?

ChromaDB is a vector database that stores test cases with semantic embeddings. This allows:
- 🔍 **Semantic search** - Find test cases by meaning, not just keywords
- 🤖 **AI integration** - Ready for RAG (Retrieval-Augmented Generation)
- 📊 **Analysis** - Your colleague can use it with Azure OpenAI

### Storage Location

- **Database Path**: `./chroma_db/`
- **Collection Name**: `test_cases`

### Data Structure

Each test case is stored with:
- **Document**: Full text of test case with all steps
- **Metadata**: Test Case ID, Title, State, Priority, Assigned To, Plan ID, Timestamp

### For Your Colleague (AI Implementation)

The ChromaDB storage is ready for:
1. **Semantic Search**: Search test cases using natural language
2. **RAG Pipeline**: Use with Azure OpenAI for intelligent test case generation
3. **Similarity Analysis**: Find similar test cases
4. **Coverage Analysis**: Identify gaps in test coverage

**Connection Details**:
```python
from chroma_storage import ChromaTestCaseStorage

storage = ChromaTestCaseStorage()
results = storage.search_test_cases("login functionality", n_results=5)
```

---

## Troubleshooting

### Error: "Failed to get test suites"
- Verify Test Plan ID is correct
- Check that PAT has "Test Management (Read)" permissions

### Error: "No test cases found"
- Ensure the Test Plan has Test Suites with test cases
- Verify PAT has access to the project

### ChromaDB Error
- Ensure `chromadb` package is installed: `pip install chromadb`
- Check that `./chroma_db/` directory has write permissions

---

## API Documentation

- [Azure DevOps REST API](https://learn.microsoft.com/en-us/rest/api/azure/devops/)
- [Test Management API](https://learn.microsoft.com/en-us/rest/api/azure/devops/test/)
- [ChromaDB Documentation](https://docs.trychroma.com/)

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     Azure DevOps Test Plan                      │
│                         (Plan ID: 1114820)                      │
└───────────────────────┬─────────────────────────────────────────┘
                        │
                        ▼
            ┌───────────────────────┐
            │  app_azure.py (UI)    │
            └───────────┬───────────┘
                        │
                        ▼
            ┌───────────────────────┐
            │ azure_devops_client.py│
            │  • Fetch Test Suites  │
            │  • Get Test Cases     │
            │  • Parse Steps        │
            └───────────┬───────────┘
                        │
            ┌───────────┴───────────┐
            │                       │
            ▼                       ▼
    ┌───────────────┐      ┌──────────────────┐
    │ Excel Export  │      │ chroma_storage.py│
    │  • Formatted  │      │  • Vector DB     │
    │  • Steps      │      │  • Embeddings    │
    │  • Download   │      │  • AI Ready      │
    └───────────────┘      └────────┬─────────┘
                                    │
                                    ▼
                          ┌──────────────────┐
                          │  Your Colleague  │
                          │  • Azure OpenAI  │
                          │  • RAG Pipeline  │
                          │  • AI Analysis   │
                          └──────────────────┘
```

---

## Next Steps (For Your Colleague)

The ChromaDB storage is ready. Your colleague can now implement:

1. **AI-based Test Case Search**
   - Use Azure OpenAI embeddings
   - Implement semantic search

2. **Test Case Generation**
   - RAG pipeline with stored test cases
   - Generate new test cases based on patterns

3. **Coverage Analysis**
   - Identify gaps in test coverage
   - Suggest new test scenarios

**All the data retrieval and storage is done!** ✅
