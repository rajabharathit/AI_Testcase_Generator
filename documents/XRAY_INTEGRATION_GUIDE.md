# 🧪 Xray Integration Guide

## Overview

The AI Testcase Generator now uses **Xray Cloud API** to fetch test cases from JIRA Test Management, replacing the previous Azure DevOps integration.

---

## 🎯 Architecture

```
JIRA Story (e.g., EAG-3306)
    ↓
Sub-Test Execution (e.g., EAG-3394)
    ↓
Xray Cloud API (GraphQL)
    ↓
Test Cases with Steps
    ↓
ChromaDB Storage (current) / PostgreSQL (future)
```

---

## 📋 Prerequisites

### 1. Xray Cloud API Credentials

You need Xray API credentials in your `.env` file:

```env
# Xray Cloud API
XRAY_CLIENT_ID=your_client_id_here
XRAY_CLIENT_SECRET=your_client_secret_here
```

**How to get credentials:**
1. Go to Xray Cloud Settings in JIRA
2. Navigate to **API Keys** section
3. Click **Create API Key**
4. Copy the Client ID and Client Secret
5. Add them to your `.env` file

For detailed instructions, see: `documents/XRAY_API_SETUP.md`

### 2. JIRA API Token

You also need JIRA credentials in `.env`:

```env
# JIRA Configuration
JIRA_BASE_URL=https://ashley-furniture-team.atlassian.net
JIRA_EMAIL=your-email@company.com
JIRA_API_TOKEN=your_jira_api_token
```

---

## 🚀 How to Use

### Step 1: Run the Application

```bash
streamlit run app.py
```

### Step 2: Navigate to "Xray Test Cases" Tab

Click on the **"Xray Test Cases"** tab in the main interface.

### Step 3: Enter Test Execution ID

1. **Find your Test Execution:**
   - Go to your JIRA story (e.g., `EAG-3306`)
   - Look for **Sub-Test Execution** subtasks (e.g., `EAG-3394`)
   - These contain the actual test cases

2. **Enter the Test Execution ID:**
   ```
   Test Execution ID: EAG-3394
   ```

3. **Click "🔍 Fetch Test Cases"**

### Step 4: View Test Cases

The app will:
1. Authenticate with Xray Cloud API
2. Fetch all test keys from the Test Execution
3. Fetch detailed steps for each test case
4. Display them in a table

### Step 5: Export or Store

**Option 1: Download Excel**
- Click **"📥 Download Excel"**
- Format: `RecID | Story ID | Test Case ID | Title | Step # | Action | Data | Expected Result`

**Option 2: Store in ChromaDB**
- Click **"💾 Store in ChromaDB"**
- Handles duplicates automatically
- View stored data in the **ChromaDB Viewer** page

---

## 📊 Data Format

### Excel Export Format

| RecID | Story ID | Test Case ID | Title | Step # | Action | Data | Expected Result |
|-------|----------|--------------|-------|--------|--------|------|-----------------|
| 1     |          | EAG-3381     | Test Login | 1 | Navigate to login page | | Login page displayed |
|       |          |              |        | 2 | Enter credentials | username, password | Fields populated |
|       |          |              |        | 3 | Click Login | | Dashboard displayed |
|       |          |              |        |   |        |      |                 |
| 2     |          | EAG-3382     | Test Search | 1 | Enter search term | "mattress" | Results shown |

**Note:** RecID, Story ID, Test Case ID, and Title only appear on the first step of each test case.

---

## 🔍 Comparison: Azure DevOps vs Xray

| Feature | Azure DevOps (Old) | Xray (New) |
|---------|-------------------|------------|
| **Input** | Test Plan ID + Test Suite ID | Test Execution ID |
| **API** | Azure DevOps REST API | Xray Cloud GraphQL API |
| **Data Source** | Azure DevOps Test Plans | JIRA Xray Test Management |
| **Test Steps** | Fetched from Azure | Fetched from Xray GraphQL |
| **Integration** | Separate from JIRA | Native JIRA integration |
| **Storage** | ChromaDB | ChromaDB (PostgreSQL planned) |

---

## ⚙️ Configuration Check

### Verify Xray Configuration

In the **Xray Test Cases** tab, you'll see:

```
JIRA URL: https://ashley-furniture-team.atlassian.net
Xray API: ✅ Configured
```

If you see `⚠️ Xray API: XRAY_CLIENT_ID is not set`, check your `.env` file.

---

## 🐛 Troubleshooting

### Error: "Xray authentication failed"

**Cause:** Invalid or missing Xray credentials

**Solution:**
1. Check `.env` file for `XRAY_CLIENT_ID` and `XRAY_CLIENT_SECRET`
2. Verify credentials are correct in Xray Cloud settings
3. Regenerate API key if needed

### Error: "Test EAG-XXXX not found"

**Cause:** Test Execution doesn't exist or no tests linked

**Solution:**
1. Verify the Test Execution key is correct
2. Check if tests are linked to the execution in JIRA
3. Ensure you have permission to view the test execution

### Error: "Failed to get tests from Test Execution"

**Cause:** GraphQL query failed or API timeout

**Solution:**
1. Check your internet connection
2. Verify Xray Cloud API is accessible
3. Try with a different Test Execution

---

## 📚 Related Documentation

- `documents/XRAY_API_SETUP.md` - How to get Xray API credentials
- `documents/README.md` - General project overview
- `RESTRUCTURE_PLAN.md` - Technical architecture details

---

## 🔮 Future Enhancements

1. **PostgreSQL Integration** - Replace ChromaDB with PostgreSQL + pgvector
2. **AI Test Generation** - Use Azure OpenAI to generate new test cases
3. **Hybrid Search** - Combine metadata + vector similarity
4. **FastAPI Backend** - Separate UI from business logic

---

## ✅ What Was Removed

The following Azure DevOps features have been removed:

- ❌ `azure_devops_client.py` (deleted)
- ❌ "Azure DevOps Test Cases" tab (replaced with "Xray Test Cases")
- ❌ "Story → Test Suite Mapping" tab (removed)
- ❌ `documents/AZURE_DEVOPS_SETUP.md` (deleted)

---

**Last Updated:** 2026-07-16
