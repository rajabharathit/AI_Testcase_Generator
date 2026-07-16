# 🚀 Quick Start Guide - Xray Integration

**Your application has been successfully migrated from Azure DevOps to Xray!** 🎉

---

## ✅ What Changed

- ❌ **Removed:** Azure DevOps integration
- ✅ **Added:** Xray Cloud API integration
- ✅ **Kept:** All credentials in `.env` file (unchanged)
- ✅ **Kept:** Excel export format (unchanged)
- ✅ **Kept:** ChromaDB storage (unchanged)

---

## 🏃 Quick Start (3 Steps)

### Step 1: Verify Configuration

Check that your `.env` file has Xray credentials:

```env
# Required for Xray integration
XRAY_CLIENT_ID=your_xray_client_id
XRAY_CLIENT_SECRET=your_xray_client_secret
```

**Don't have them?** See `documents/XRAY_API_SETUP.md`

### Step 2: Run the Application

```bash
streamlit run app.py
```

### Step 3: Fetch Test Cases

1. Click **"Xray Test Cases"** tab
2. Enter Test Execution ID (e.g., `EAG-3394`)
3. Click **"🔍 Fetch Test Cases"**

That's it! ✨

---

## 📋 Example: Fetch Test Cases

### Input:
```
Test Execution ID: EAG-3394
```

### Output:
```
✅ Successfully fetched 18 test cases from Test Execution EAG-3394

Test Execution    Total Test Cases    Total Steps
    EAG-3394             18                257

[Table showing all test cases with steps]

[📥 Download Excel]  [💾 Store in ChromaDB]
```

---

## 🗂️ File Structure

```
AI_Testcase_Generator/
├── app.py                          # ✏️ Updated - Xray integration
├── xray_client.py                  # ✨ New - Xray API client
├── config.py                       # ✏️ Updated - Xray validation
├── jira_service.py                 # ✅ Unchanged
├── chroma_storage.py               # ✅ Unchanged
├── .env                            # ✅ Unchanged - All credentials intact
├── requirements.txt                # ✅ Unchanged
│
├── documents/
│   ├── XRAY_INTEGRATION_GUIDE.md   # ✨ New - How to use Xray
│   ├── XRAY_API_SETUP.md           # ✅ Existing - Xray credentials guide
│   └── README.md                   # ✅ Existing
│
├── MIGRATION_SUMMARY.md            # ✨ New - What changed
├── RESTRUCTURE_PLAN.md             # ✨ New - Architecture details
├── TESTING_GUIDE.md                # ✨ New - How to test
└── QUICK_START.md                  # ✨ New - This file

❌ Deleted:
├── azure_devops_client.py          # ❌ Removed
└── documents/AZURE_DEVOPS_SETUP.md # ❌ Removed
```

---

## 🎯 How to Find Test Execution ID

### Option 1: From JIRA Story

1. Go to your JIRA story (e.g., `EAG-3306`)
2. Look for **Subtasks** section
3. Find "Sub-Test Execution" (e.g., `EAG-3394`)
4. Use that ID in the app

### Option 2: From Xray Test Execution

1. Go to Xray in JIRA
2. Navigate to **Test Executions**
3. Open a Test Execution
4. Copy the key (e.g., `EAG-3394`)

---

## 📊 Excel Export Format

Same format as before:

| RecID | Story ID | Test Case ID | Title | Step # | Action | Data | Expected Result |
|-------|----------|--------------|-------|--------|--------|------|-----------------|
| 1     |          | EAG-3381     | Test Login | 1 | Navigate... | | Page displayed |
|       |          |              |        | 2 | Enter... | user, pwd | Fields filled |

**Rules:**
- RecID, Story ID, Test Case ID, Title → **First step only**
- Blank row between test cases
- No HTML tags

---

## 💾 ChromaDB Storage

### Store Test Cases:
```
1. Fetch test cases from Xray
2. Click "💾 Store in ChromaDB"
3. View in "ChromaDB Viewer" page
```

### Duplicate Handling:
- **New cases:** Stored automatically
- **Duplicates:** Skipped (no changes)
- **Modified cases:** You choose:
  - "🔄 Update Existing" → Overwrites old data
  - "⏭️ Skip Modified" → Keeps old data

---

## 🔍 Tabs Overview

### 1. Sprint Stories
- Fetch stories from JIRA sprint
- View story list with filters

### 2. Story Details
- View detailed information about a story
- See description, acceptance criteria

### 3. Xray Test Cases ⭐ **NEW**
- **Fetch test cases from Xray Test Execution**
- Download Excel export
- Store in ChromaDB

### 4. Search by Label
- Search stories by label (e.g., "Luxe")
- Filter and export results

### 5. Advanced Search
- Use JQL queries for complex searches

---

## ⚙️ Configuration Check

When you open the app:

```
JIRA URL: https://ashley-furniture-team.atlassian.net
Xray API: ✅ Configured
```

If you see `⚠️ Not Configured`:
1. Check `.env` file
2. Add missing credentials
3. Restart the app

---

## 📚 Documentation

| Document | Purpose |
|----------|---------|
| `QUICK_START.md` | **Start here** - Quick overview |
| `documents/XRAY_INTEGRATION_GUIDE.md` | Detailed usage guide |
| `MIGRATION_SUMMARY.md` | What changed in migration |
| `TESTING_GUIDE.md` | How to test the app |
| `documents/XRAY_API_SETUP.md` | Get Xray API credentials |

---

## 🐛 Troubleshooting

### Problem: "Module not found: xray_client"
**Solution:** Ensure `xray_client.py` exists in project root.

### Problem: "Xray authentication failed"
**Solution:** Check `XRAY_CLIENT_ID` and `XRAY_CLIENT_SECRET` in `.env`.

### Problem: "No test cases found"
**Solution:** Verify Test Execution ID exists and has linked tests.

### Problem: "Import errors when running app"
**Solution:** Run `pip install -r requirements.txt`

---

## ✅ Verification Checklist

Before using the app, verify:

- [ ] `.env` file has Xray credentials
- [ ] Ran `pip install -r requirements.txt`
- [ ] App starts with `streamlit run app.py`
- [ ] "Xray Test Cases" tab exists
- [ ] Xray API shows "✅ Configured"

---

## 🎉 You're Ready!

Your application is now using Xray for test management instead of Azure DevOps.

**Try it:**
```bash
streamlit run app.py
```

**Questions?** Check:
- `documents/XRAY_INTEGRATION_GUIDE.md`
- `TESTING_GUIDE.md`

---

**Happy Testing!** 🚀
