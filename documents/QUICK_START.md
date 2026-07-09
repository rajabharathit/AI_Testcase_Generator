# Quick Start Guide

## 🚀 Run the Application

### Windows:
```bash
run.bat
```

### Command Line:
```bash
python -m streamlit run app.py
```

---

## 📊 Azure DevOps Test Cases Tab

### How to Use:

1. **Navigate** to the "Azure DevOps Test Cases" tab
2. **Enter Test Plan ID**: `1114820` (or your Test Plan ID)
3. **Click** "🔍 Fetch Test Cases"
4. **Wait** for all test cases to load from all suites
5. **Choose**:
   - **📥 Export to Excel** → Download formatted Excel file
   - **💾 Store in ChromaDB** → Save for AI analysis

---

## ✅ What You Get

### Excel Export:
- Test Case ID
- Title
- State
- Priority
- Assigned To
- Step # (1, 2, 3...)
- Action (clean text)
- Expected Result (clean text)
- Blank rows between test cases

### ChromaDB Storage:
- Vector embeddings for semantic search
- Metadata: ID, Title, State, Priority, Plan ID
- Ready for AI/RAG implementation
- Stored in: `./chroma_db/`

---

## 🔧 Configuration

All settings in `.env` file:

```env
# Azure DevOps (Already configured)
AZURE_DEVOPS_ORG=ashleyfurniture
AZURE_DEVOPS_PROJECT=Modern Ashley Retail Systems
AZURE_DEVOPS_PAT=your_pat_token

# Azure OpenAI (For your colleague's AI implementation)
AZURE_OPENAI_API_KEY=your_key
AZURE_OPENAI_ENDPOINT=your_endpoint
AZURE_OPENAI_DEPLOYMENT_NAME=gpt-5.2
```

---

## 📁 Project Structure

```
app.py                    ← Main UI (updated with Azure DevOps tab)
├── Tab 1: Sprint Stories
├── Tab 2: Story Details
├── Tab 3: Azure DevOps Test Cases  ⭐ NEW
├── Tab 4: Search by Label
└── Tab 5: Advanced Search

azure_devops_client.py    ← Azure DevOps API client
chroma_storage.py         ← ChromaDB storage manager
config.py                 ← Configuration loader
.env                      ← Credentials (already configured)
```

---

## 👥 For Your Colleague (AI Team)

After you store test cases in ChromaDB, your colleague can use:

```python
from chroma_storage import ChromaTestCaseStorage

# Initialize storage
storage = ChromaTestCaseStorage()

# Search test cases semantically
results = storage.search_test_cases("login functionality", n_results=5)

# Get all stored test cases
all_cases = storage.get_all_test_cases()

# Get statistics
stats = storage.get_statistics()
print(f"Total test cases: {stats['total_test_cases']}")
```

**Azure OpenAI is already configured** in `.env` for RAG implementation!

---

## 📖 Full Documentation

- **Azure DevOps Setup**: `AZURE_DEVOPS_SETUP.md`
- **Xray Setup**: `XRAY_API_SETUP.md` (disabled in UI)
- **General Setup**: `SETUP_GUIDE.md`

---

## ✨ Features

✅ **Single Test Plan ID Input** - That's all you need!  
✅ **Automatic Suite Discovery** - Finds all suites in the plan  
✅ **Clean Test Steps** - No HTML tags, proper formatting  
✅ **Sequential Step Numbers** - 1, 2, 3... (not 0, 3, 4...)  
✅ **Excel Export** - Formatted and ready to share  
✅ **ChromaDB Storage** - Vector embeddings for AI  
✅ **Jira Integration** - Original features still available  
✅ **Xray Disabled** - Hidden from UI (code preserved)  

---

**Ready to use! Just run `run.bat` and go to the Azure DevOps tab!** 🎉
