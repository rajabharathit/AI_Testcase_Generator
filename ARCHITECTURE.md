# 🏗️ AI Test Case Generator - Architecture

## 📊 System Overview

The AI Test Case Generator is a Streamlit-based application that integrates with Jira and Xray to fetch user stories and test cases, stores them in ChromaDB for semantic search, and generates AI-powered test cases.

---

## 🎯 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     Streamlit Web UI                            │
│  ┌──────────┬──────────────┬─────────────┬──────────────────┐  │
│  │ Stories  │ Xray Tests   │ ChromaDB    │ AI Generator     │  │
│  │ Tab      │ Tab          │ Viewer      │ Tab              │  │
│  └──────────┴──────────────┴─────────────┴──────────────────┘  │
└───────────────────────┬─────────────────────────────────────────┘
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│ Jira Service │ │ Xray Client  │ │ ChromaDB     │
│              │ │              │ │ Storage      │
└──────┬───────┘ └──────┬───────┘ └──────┬───────┘
       │                │                │
       ▼                ▼                ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│ Jira REST    │ │ Xray Cloud   │ │ ChromaDB     │
│ API v3       │ │ API v2       │ │ (Local)      │
└──────────────┘ └──────────────┘ └──────────────┘
```

---

## 🗄️ Data Storage Architecture

### **ChromaDB - 2 Collection Architecture**

```
┌─────────────────────────────────────────────────────────────┐
│                      ChromaDB Client                        │
│                   (./chroma_db directory)                   │
└─────────────────┬───────────────────────────────────────────┘
                  │
        ┌─────────┴─────────┐
        │                   │
        ▼                   ▼
┌───────────────────┐  ┌───────────────────────────────────┐
│    COLLECTION 1   │  │         COLLECTION 2              │
│     "stories"     │  │      "test_cases_v2"              │
├───────────────────┤  ├───────────────────────────────────┤
│                   │  │                                   │
│ • story_key       │  │ • test_key                        │
│ • title           │  │ • story_key (FK)                  │
│ • description     │  │ • summary                         │
│ • acceptance_     │  │ • step_count                      │
│   criteria        │  │ • steps_json ← ALL STEPS HERE!    │
│ • test_case_count │  │   [                               │
│                   │  │     {Step:1, Action:"...",        │
│ Vector Embedding  │  │      Data:"...",                  │
│ (Automatic)       │  │      Expected Result:"..."},      │
│                   │  │     {Step:2, ...},                │
│                   │  │     ...                           │
│                   │  │   ]                               │
│                   │  │                                   │
│                   │  │ Vector Embedding                  │
│                   │  │ (Automatic)                       │
└───────────────────┘  └───────────────────────────────────┘
        │                           │
        └───────────┬───────────────┘
                    │
                    ▼
        ┌─────────────────────────┐
        │  Semantic Search        │
        │  (Vector Similarity)    │
        └─────────────────────────┘
```

**Key Point:** All test steps for a test case are stored in **ONE ROW** as JSON!

---

## 🔄 Data Flow Architecture

### **1. Story & Test Fetching Flow**

```
User Input (Story ID)
        │
        ▼
┌──────────────────┐
│  Jira Service    │  ← Fetch Story Details
│  get_issue()     │
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────┐
│  Story Data                          │
│  • key, summary, description         │
│  • acceptance_criteria, status       │
│  • labels, epic_link, assignee       │
└────────┬─────────────────────────────┘
         │
         ▼
User Input (Test Execution ID)
         │
         ▼
┌──────────────────┐
│  Xray Client     │  ← Fetch Test Cases
│  authenticate()  │     via GraphQL
│  get_tests_...() │
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────┐
│  Test Cases with Steps               │
│  [                                   │
│    {                                 │
│      key: "TC-001",                  │
│      title: "...",                   │
│      steps: [                        │
│        {Step:1, Action:"...", ...},  │
│        {Step:2, Action:"...", ...}   │
│      ]                               │
│    }                                 │
│  ]                                   │
└────────┬─────────────────────────────┘
         │
         ▼
┌──────────────────┐
│ ChromaDB Storage │  ← Store in ChromaDB
│ store_complete_  │
│ story_with_tests │
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────┐
│  ChromaDB Collections                │
│  • stories                           │
│  • test_cases_v2 (steps as JSON)     │
└──────────────────────────────────────┘
```

---

## 🧠 AI Test Generation Flow

```
User Selects Story
        │
        ▼
┌──────────────────┐
│ ChromaDB Storage │  ← Find Similar Stories
│ search_similar_  │     (Vector Search)
│ stories()        │
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────┐
│  Similar Stories                     │
│  • Top 5 similar stories             │
│  • Based on semantic similarity      │
│  • Includes their test cases         │
└────────┬─────────────────────────────┘
         │
         ▼
┌──────────────────┐
│ Prompt Builder   │  ← Build AI Prompt
│                  │     with context
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────┐
│  AI Prompt                           │
│  • Target story details              │
│  • Similar stories (context)         │
│  • Existing test cases (examples)    │
│  • Generation instructions           │
└────────┬─────────────────────────────┘
         │
         ▼
┌──────────────────┐
│ OpenAI API       │  ← Generate Tests
│ GPT-4            │
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────┐
│  Generated Test Cases                │
│  • AI-generated tests                │
│  • Complete with steps               │
│  • Based on similar stories          │
└────────┬─────────────────────────────┘
         │
         ▼
┌──────────────────┐
│ User Review      │  ← Approve/Edit/Delete
│ & Approval       │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Store in         │  ← Save approved tests
│ ChromaDB         │
└──────────────────┘
```

---

## 🎨 Component Architecture

### **Frontend (Streamlit)**

```
┌─────────────────────────────────────────────────────────┐
│                      app.py                             │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  Tab 1: Story Management                                │
│  ├─ Fetch stories from Jira                            │
│  ├─ Display story details                              │
│  └─ Filter and search                                  │
│                                                         │
│  Tab 2: Xray Test Cases                                │
│  ├─ Sub-tab: Test Sets                                 │
│  ├─ Sub-tab: Test Executions                           │
│  ├─ Sub-tab: All Tests                                 │
│  ├─ Sub-tab: Test Details                              │
│  └─ Sub-tab: Import Tests                              │
│                                                         │
│  Tab 3: Story to Test Cases                            │
│  ├─ Fetch tests via Xray GraphQL API                   │
│  ├─ Display test cases with steps                      │
│  ├─ Store in ChromaDB button                           │
│  └─ Download Excel                                     │
│                                                         │
│  Tab 4: AI Test Generator (Future)                     │
│  └─ Generate tests using AI                            │
│                                                         │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│              pages/ChromaDB_Viewer.py                   │
├─────────────────────────────────────────────────────────┤
│  • View all stories                                     │
│  • View all test cases                                  │
│  • View all test steps                                  │
│  • Search and filter                                    │
│  • Clear collections                                    │
└─────────────────────────────────────────────────────────┘
```

---

## 🔧 Backend Services

### **Service Layer**

```
┌─────────────────────────────────────────────────────────┐
│                   jira_service.py                       │
├─────────────────────────────────────────────────────────┤
│  class JiraService:                                     │
│    • __init__(base_url, email, api_token)              │
│    • get_issue(issue_key)                              │
│    • search_issues(jql)                                │
│    • get_issue_links(issue_key)                        │
│    • _make_request(method, endpoint)                   │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│                   xray_client.py                        │
├─────────────────────────────────────────────────────────┤
│  class XrayCloudClient:                                 │
│    • __init__(client_id, client_secret)                │
│    • authenticate()  → Bearer token                    │
│    • get_tests_from_test_execution(exec_key)           │
│    • get_test_details_with_steps(test_key)             │
│    • export_to_excel(test_cases)                       │
│    • _clean_html(html_text)                            │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│                 chroma_storage.py                       │
├─────────────────────────────────────────────────────────┤
│  class ChromaTestCaseStorage:                           │
│    • __init__(persist_directory)                       │
│    • store_complete_story_with_tests(...)              │
│    • store_story(story_key, summary, ...)              │
│    • store_test_case_with_steps(test_key, steps, ...)  │
│    • get_all_stories()                                 │
│    • get_all_test_cases_new()                          │
│    • get_test_cases_by_story(story_key)                │
│    • get_test_case_by_key(test_key)                    │
│    • search_similar_stories(query)                     │
│    • get_statistics()                                  │
│    • _clean_text(text)                                 │
└─────────────────────────────────────────────────────────┘
```

---

## 🔐 Authentication Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      .env File                          │
├─────────────────────────────────────────────────────────┤
│  JIRA_BASE_URL=https://your-domain.atlassian.net       │
│  JIRA_EMAIL=your-email@example.com                     │
│  JIRA_API_TOKEN=your-jira-api-token                    │
│                                                         │
│  XRAY_CLIENT_ID=your-xray-client-id                    │
│  XRAY_CLIENT_SECRET=your-xray-client-secret            │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                    config.py                            │
├─────────────────────────────────────────────────────────┤
│  class Config:                                          │
│    JIRA_BASE_URL = os.getenv('JIRA_BASE_URL')          │
│    JIRA_EMAIL = os.getenv('JIRA_EMAIL')                │
│    JIRA_API_TOKEN = os.getenv('JIRA_API_TOKEN')        │
│    XRAY_CLIENT_ID = os.getenv('XRAY_CLIENT_ID')        │
│    XRAY_CLIENT_SECRET = os.getenv('XRAY_CLIENT_SECRET')│
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
                ┌─────────┴─────────┐
                │                   │
                ▼                   ▼
    ┌─────────────────┐    ┌─────────────────┐
    │ Jira Service    │    │ Xray Client     │
    │ HTTPBasicAuth   │    │ OAuth2 Bearer   │
    └─────────────────┘    └─────────────────┘
```

---

## 📦 Dependencies

```
requirements.txt:
├─ streamlit==1.31.0        # Web UI framework
├─ requests==2.31.0         # HTTP requests
├─ python-dotenv==1.0.0     # Environment variables
├─ pandas==2.2.0            # Data manipulation
├─ openai==1.12.0           # AI generation (future)
├─ openpyxl==3.1.2          # Excel export
└─ chromadb==0.4.22         # Vector database
```

---

## 🚀 Deployment Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  Local Development                      │
├─────────────────────────────────────────────────────────┤
│  1. Clone repository                                    │
│  2. Install dependencies: pip install -r requirements.txt│
│  3. Configure .env file                                 │
│  4. Run: streamlit run app.py                           │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│              Production (Future Options)                │
├─────────────────────────────────────────────────────────┤
│  Option 1: Streamlit Cloud                             │
│  • Deploy directly from GitHub                          │
│  • Automatic SSL                                        │
│  • Secrets management                                   │
│                                                         │
│  Option 2: Docker Container                             │
│  • Dockerfile included                                  │
│  • Deploy to AWS/Azure/GCP                              │
│  • Scalable infrastructure                              │
│                                                         │
│  Option 3: Traditional Server                           │
│  • Nginx reverse proxy                                  │
│  • Systemd service                                      │
│  • PM2 process manager                                  │
└─────────────────────────────────────────────────────────┘
```

---

## 📊 Data Models

### **Story Model**
```python
{
    "story_key": "AGRDIG-001",
    "title": "User can login",
    "description": "As a user, I want to login...",
    "acceptance_criteria": "AC1: ...\nAC2: ...",
    "status": "In Progress",
    "priority": "High",
    "labels": ["authentication", "security"],
    "epic_link": "EPIC-100",
    "test_case_count": 5
}
```

### **Test Case Model (with Steps as JSON)**
```python
{
    "test_key": "TC-001",
    "story_key": "AGRDIG-001",
    "summary": "Verify login functionality",
    "step_count": 3,
    "steps": [  # Stored as JSON string in ChromaDB
        {
            "Step": 1,
            "Action": "Navigate to login page",
            "Data": "URL: https://example.com/login",
            "Expected Result": "Login page loads"
        },
        {
            "Step": 2,
            "Action": "Enter credentials",
            "Data": "Username: test@example.com",
            "Expected Result": "Credentials accepted"
        },
        {
            "Step": 3,
            "Action": "Click login button",
            "Data": "",
            "Expected Result": "User logged in"
        }
    ]
}
```

---

## 🎯 Key Architecture Decisions

### **1. Why ChromaDB?**
- ✅ Built-in vector embeddings
- ✅ Semantic similarity search
- ✅ No separate vector database needed
- ✅ Simple Python integration
- ✅ Local storage (no external dependencies)

### **2. Why Steps as JSON?**
- ✅ All steps in one row (your requirement)
- ✅ Simpler data model
- ✅ Easier to retrieve complete test case
- ✅ Flexible JSON format
- ✅ No need for separate steps collection

### **3. Why Xray GraphQL API?**
- ✅ More efficient than REST
- ✅ Single query for all data
- ✅ Direct access to test steps
- ✅ Better performance

---

**Architecture designed for simplicity, scalability, and AI-powered test generation!** 🚀
