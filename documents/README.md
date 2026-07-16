# 📚 AI Testcase Generator - Documentation

**Version:** 2.0 - Xray Integration
**Last Updated:** 2026-07-16

---

## 🎯 Overview

The **AI Testcase Generator** is a Streamlit-based application that helps you:
- Fetch JIRA stories and test cases
- Retrieve test cases from **Xray Test Management** (JIRA plugin)
- Export test cases to Excel with proper formatting
- Store test cases in ChromaDB for future AI-powered generation
- Search and filter JIRA stories

---

## 🚀 Quick Start

**New to this project?** Start here:

1. **[QUICK_START.md](QUICK_START.md)** - 5-minute setup guide
2. **[SETUP_GUIDE.md](SETUP_GUIDE.md)** - Detailed environment setup
3. **[XRAY_API_SETUP.md](XRAY_API_SETUP.md)** - Get Xray API credentials

---

## 📖 Documentation Index

### **Getting Started**
| Document | Description |
|----------|-------------|
| **[QUICK_START.md](QUICK_START.md)** | Quick 3-step guide to start using the app |
| **[SETUP_GUIDE.md](SETUP_GUIDE.md)** | Detailed setup instructions |
| **[XRAY_API_SETUP.md](XRAY_API_SETUP.md)** | How to get Xray Cloud API credentials |

### **User Guides**
| Document | Description |
|----------|-------------|
| **[XRAY_INTEGRATION_GUIDE.md](XRAY_INTEGRATION_GUIDE.md)** | Complete guide to Xray integration |
| **[TESTING_GUIDE.md](TESTING_GUIDE.md)** | Testing checklist (10 tests) |

### **Technical Documentation**
| Document | Description |
|----------|-------------|
| **[ARCHITECTURE.md](ARCHITECTURE.md)** | System architecture and roadmap |
| **[MIGRATION_SUMMARY.md](MIGRATION_SUMMARY.md)** | Azure DevOps → Xray migration |
| **[XRAY_API_FIX.md](XRAY_API_FIX.md)** | GraphQL query fix documentation |

---

## ✨ Key Features

### **1. JIRA Integration**
- Fetch stories by Sprint ID
- View story details with acceptance criteria
- Search by labels
- Advanced JQL search

### **2. Xray Test Management** ⭐ **NEW**
- Fetch test cases from Test Executions
- Get detailed test steps (Action, Data, Expected Result)
- Support for manual and automated tests
- HTML tag cleaning

### **3. Excel Export**
- Standardized format with RecID
- Proper step-by-step layout
- Blank rows between test cases
- Story ID linking

### **4. ChromaDB Storage**
- Store test cases for AI context
- Duplicate detection
- Update existing test cases
- View stored data

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────┐
│         Streamlit UI (app.py)               │
├─────────────────────────────────────────────┤
│  ┌──────────┐  ┌──────────┐  ┌──────────┐ │
│  │  JIRA    │  │  Xray    │  │ ChromaDB │ │
│  │ Service  │  │  Client  │  │ Storage  │ │
│  └──────────┘  └──────────┘  └──────────┘ │
│       │             │              │       │
│  JIRA REST    Xray GraphQL    ChromaDB    │
│     API          API            (Local)    │
└─────────────────────────────────────────────┘
```

See **[ARCHITECTURE.md](ARCHITECTURE.md)** for details.

---

## 📋 Prerequisites

- Python 3.9+
- JIRA account with API token
- Xray Cloud API credentials
- Streamlit

---

## 🔧 Installation

```bash
# 1. Clone repository
git clone <repository-url>
cd AI_Testcase_Generator

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure .env file (see SETUP_GUIDE.md)

# 4. Run application
streamlit run app.py
```

---

## 🎮 Usage

### **Fetch Test Cases from Xray**

1. Go to **"Xray Test Cases"** tab
2. Enter Test Execution ID (e.g., `EAG-3394`)
3. Click **"🔍 Fetch Test Cases"**
4. Download Excel or Store in ChromaDB

See **[XRAY_INTEGRATION_GUIDE.md](XRAY_INTEGRATION_GUIDE.md)** for complete guide.

---

## 📁 Project Structure

```
AI_Testcase_Generator/
├── app.py                  # Main Streamlit application
├── config.py               # Configuration
├── jira_service.py         # JIRA REST API client
├── xray_client.py          # Xray GraphQL client
├── chroma_storage.py       # ChromaDB handler
├── test_xray_api.py        # Diagnostic test script
├── requirements.txt        # Dependencies
├── .env                    # Environment variables
├── documents/              # 📚 All documentation
└── pages/                  # Additional Streamlit pages
```

---

## 🤝 Support

For questions or issues:
1. **[XRAY_INTEGRATION_GUIDE.md](XRAY_INTEGRATION_GUIDE.md)** - Xray issues
2. **[TESTING_GUIDE.md](TESTING_GUIDE.md)** - Testing help
3. **[XRAY_API_FIX.md](XRAY_API_FIX.md)** - API errors

---

## 🔮 Roadmap

- ✅ JIRA integration
- ✅ Xray Cloud API integration
- ✅ Excel export
- ✅ ChromaDB storage
- 🔄 PostgreSQL + pgvector (planned)
- 🔄 Azure OpenAI integration (planned)
- 🔄 AI test case generation (planned)

---

**Happy Testing!** 🚀
