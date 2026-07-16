# 🧪 Testing Guide - Xray Integration

This guide helps you test the new Xray integration to ensure everything is working correctly.

---

## 📋 Prerequisites

1. **Environment Variables** - Verify `.env` file has:
   ```env
   JIRA_BASE_URL=https://ashley-furniture-team.atlassian.net
   JIRA_EMAIL=your-email@company.com
   JIRA_API_TOKEN=your_jira_token
   XRAY_CLIENT_ID=your_xray_client_id
   XRAY_CLIENT_SECRET=your_xray_client_secret
   ```

2. **Python Packages** - Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. **Test Data** - You'll need:
   - A valid Test Execution ID (e.g., `EAG-3394`)
   - Access to JIRA and Xray

---

## 🚀 Test 1: Run the Application

### Step 1: Start the App
```bash
streamlit run app.py
```

### Expected Result:
- ✅ App starts without errors
- ✅ Browser opens to `http://localhost:8501`
- ✅ Title shows "Jira Test Case Generator"

### Troubleshooting:
- If import errors occur, run `pip install -r requirements.txt`
- If `.env` errors occur, check file exists in project root

---

## 🧪 Test 2: Verify Tab Structure

### Steps:
1. Look at the tab bar at the top of the page

### Expected Result:
- ✅ Tab 1: "Sprint Stories"
- ✅ Tab 2: "Story Details"
- ✅ Tab 3: "Xray Test Cases" (new!)
- ✅ Tab 4: "Search by Label"
- ✅ Tab 5: "Advanced Search"

### ❌ Should NOT See:
- ❌ "Azure DevOps Test Cases" tab
- ❌ "Story → Test Suite Mapping" tab

---

## 🔍 Test 3: Xray Configuration Check

### Steps:
1. Click on **"Xray Test Cases"** tab
2. Look at the top-left section

### Expected Result:
```
JIRA URL: https://ashley-furniture-team.atlassian.net
Xray API: ✅ Configured
```

### If You See:
```
Xray API: ⚠️ XRAY_CLIENT_ID is not set
```

**Action:** Check your `.env` file and add Xray credentials.

---

## 📥 Test 4: Fetch Test Cases from Xray

### Steps:
1. Go to **"Xray Test Cases"** tab
2. Enter a Test Execution ID: `EAG-3394`
3. Click **"🔍 Fetch Test Cases"**

### Expected Result:
- ✅ Progress bar shows fetching status
- ✅ Success message: "Successfully fetched X test cases from Test Execution EAG-3394"
- ✅ Metrics displayed:
  ```
  Test Execution: EAG-3394
  Total Test Cases: 18
  Total Steps: 257
  ```
- ✅ Table shows test cases with columns:
  - S.No
  - Test Key
  - Title
  - Type
  - Steps

### Troubleshooting:
- **Error: "Xray authentication failed"**
  - Check XRAY_CLIENT_ID and XRAY_CLIENT_SECRET in `.env`
  - Verify credentials in Xray Cloud settings

- **Error: "Test Execution not found"**
  - Verify the Test Execution ID exists in JIRA
  - Ensure you have permission to view it

---

## 📊 Test 5: Excel Export

### Steps:
1. After fetching test cases (Test 4)
2. Click **"📥 Download Excel"** button

### Expected Result:
- ✅ Excel file downloads: `xray_test_cases_EAG-3394_YYYYMMDD_HHMMSS.xlsx`
- ✅ File opens in Excel/Sheets
- ✅ Columns present:
  - RecID
  - Story ID
  - Test Case ID
  - Title
  - Step #
  - Action
  - Data
  - Expected Result

### Verify Format:
- ✅ RecID, Story ID, Test Case ID, and Title only on first step
- ✅ Subsequent steps have these fields blank
- ✅ Blank row between test cases
- ✅ No HTML tags in content (e.g., `<p>`, `&nbsp;`)

---

## 💾 Test 6: ChromaDB Storage

### Steps:
1. After fetching test cases (Test 4)
2. Click **"💾 Store in ChromaDB"** button

### Expected Result - First Time:
- ✅ Message: "✅ Successfully stored! Added: 18 | Updated: 0 | Skipped: 0"
- ✅ Balloons animation plays 🎈

### Expected Result - Second Time (Duplicate):
- ✅ Message: "ℹ️ Not stored - All test cases already exist. Added: 0 | Updated: 0 | Skipped: 18"
- ❌ No balloons

### If Modified Cases Exist:
- ✅ Warning: "⚠️ X test case(s) already exist with different steps!"
- ✅ Two buttons shown:
  - "🔄 Update Existing"
  - "⏭️ Skip Modified"

---

## 👀 Test 7: ChromaDB Viewer

### Steps:
1. Go to the sidebar
2. Click **"ChromaDB Viewer"** link (or navigate to pages)
3. Or go to: `http://localhost:8501/ChromaDB_Viewer`

### Expected Result:
- ✅ Page title: "ChromaDB Test Case Viewer"
- ✅ Metrics showing:
  - Total Test Cases
  - Total Test Plans/Executions
  - Total Steps
- ✅ Table with columns:
  - RecID
  - Story ID
  - Test Case ID
  - Title
  - Step #
  - Action
  - Expected Result

### Verify Data:
- ✅ Test cases from EAG-3394 are visible
- ✅ Formatting matches Excel export
- ✅ HTML is cleaned (no tags)

---

## 🔄 Test 8: No Azure DevOps References

### Steps:
1. Search the entire UI for "Azure DevOps"
2. Check all tabs
3. Check sidebar

### Expected Result:
- ❌ No "Azure DevOps" text anywhere
- ❌ No "Test Suite ID" inputs
- ❌ No "Test Plan ID" (except in old ChromaDB data)

### Acceptable References:
- ✅ In ChromaDB Viewer: Old data may still show Azure DevOps Test Plan IDs
- ✅ In `.env` file: Old Azure DevOps variables (not used)

---

## 🧹 Test 9: Code Verification

### Run Python Compile Check:
```bash
# Check for syntax errors
python -m py_compile app.py
python -m py_compile xray_client.py
python -m py_compile config.py
```

### Expected Result:
- ✅ No output (means no syntax errors)

### If Errors:
- Check the error message
- Fix syntax issues
- Rerun compile check

---

## 📝 Test 10: Documentation Check

### Steps:
1. Verify these files exist:
   ```bash
   ls documents/XRAY_INTEGRATION_GUIDE.md
   ls MIGRATION_SUMMARY.md
   ls RESTRUCTURE_PLAN.md
   ```

2. Verify these files are deleted:
   ```bash
   ls azure_devops_client.py  # Should error: "cannot find"
   ls documents/AZURE_DEVOPS_SETUP.md  # Should error
   ```

### Expected Result:
- ✅ New documentation exists
- ✅ Old Azure DevOps files deleted

---

## ✅ Final Checklist

After completing all tests, verify:

- [ ] Application starts without errors
- [ ] "Xray Test Cases" tab exists
- [ ] No "Azure DevOps" tabs visible
- [ ] Xray API shows "✅ Configured"
- [ ] Can fetch test cases from Test Execution
- [ ] Excel export works correctly
- [ ] ChromaDB storage works
- [ ] ChromaDB Viewer displays data
- [ ] No Azure DevOps references in UI
- [ ] No Python syntax errors

---

## 🎉 Success Criteria

**All tests pass** = Migration successful! ✅

If any test fails, refer to:
- `documents/XRAY_INTEGRATION_GUIDE.md` - Usage guide
- `MIGRATION_SUMMARY.md` - What changed
- Error details in Streamlit UI

---

## 🐛 Common Issues

### Issue 1: "Module not found: xray_client"
**Solution:** Ensure `xray_client.py` exists in project root.

### Issue 2: "XRAY_CLIENT_ID is not set"
**Solution:** Add Xray credentials to `.env` file.

### Issue 3: "Xray authentication failed"
**Solution:** Verify credentials in Xray Cloud → API Keys.

### Issue 4: "Test Execution not found"
**Solution:** Use a valid Test Execution ID from your JIRA instance.

---

**Last Updated:** 2026-07-16
