# Story → Test Suite Mapping Feature

## Overview

The **Story → Test Suite Mapping** feature allows you to link JIRA stories to specific Azure DevOps Test Suites, providing complete traceability between requirements and test cases.

---

## Why Use This Feature?

✅ **Traceability** - Track which test cases belong to which user story  
✅ **Selective Testing** - Test only what's relevant to a specific story  
✅ **Better Reporting** - Know exactly which tests validate each story  
✅ **No Xray Dependency** - Works without Xray API access  
✅ **Manual Control** - You decide which test suite maps to which story  

---

## How to Use

### Step 1: Navigate to the Tab

1. Open the application
2. Click on the **"Story → Test Suite Mapping"** tab

### Step 2: Fetch JIRA Story

1. Enter your JIRA Story ID (e.g., `EAG-3010`)
2. Click **"🔍 Fetch Story"**
3. Verify the story details (title, status, assignee)

### Step 3: Link to Test Suite

1. Enter your Azure DevOps **Test Plan ID** (e.g., `1114820`)
2. Enter your Azure DevOps **Test Suite ID** (e.g., `1401605`)
   - **Note:** The Test Suite ID is the specific suite within the test plan
3. Click **"📋 Fetch Test Cases"**

### Step 4: Review Test Cases

- View all test cases in the selected suite
- See metrics: Total test cases, total steps, suite ID
- Review the test case list with IDs, titles, and step counts

### Step 5: Export or Store

**Option A: Download Excel**
- Click **"📥 Download Excel"**
- File will be named: `story_EAG-3010_suite_1401605_YYYYMMDD_HHMMSS.xlsx`

**Option B: Store in ChromaDB**
- Click **"💾 Store in ChromaDB with Story Link"**
- Test cases will be stored with the story mapping
- You can later filter by story in the ChromaDB Viewer

---

## Finding Your Test Suite ID

### Method 1: Azure DevOps Web UI

1. Go to Azure DevOps
2. Navigate to **Test Plans** → Your Test Plan
3. Click on a Test Suite in the left panel
4. Look at the URL: `.../_testPlans/define?planId=XXXX&suiteId=YYYY`
5. The `suiteId=YYYY` is your Test Suite ID

### Method 2: Azure DevOps API

```python
# Get all suites in a test plan
client = AzureDevOpsClient()
suites = client.get_test_suites(plan_id=1114820)

# Each suite has:
# - id: Test Suite ID
# - name: Suite name
```

---

## Data Storage

When you store test cases with story mapping, ChromaDB saves:

- **Test Case ID** - Azure DevOps test case ID
- **Title** - Test case title
- **Plan ID** - Azure DevOps Test Plan ID
- **Suite ID** - Azure DevOps Test Suite ID
- **Story Key** - JIRA story key (e.g., EAG-3010)
- **Story Title** - JIRA story title
- **Step Count** - Number of test steps
- **Stored At** - Timestamp when stored

---

## Example Workflow

**Scenario:** You're working on story `EAG-3010` for implementing Purple Mattress search functionality.

1. **Fetch Story:**
   - Story ID: `EAG-3010`
   - Title: "Implement Purple Mattress Search"
   - Status: In Progress

2. **Link Test Suite:**
   - Test Plan ID: `1114820` (Main Test Plan)
   - Test Suite ID: `1401605` (Purple Mattress Tests)
   - Found: 12 test cases

3. **Review Tests:**
   - TC 1213361: Verify Purple mattress search (4 steps)
   - TC 1213364: Verify search filters (3 steps)
   - TC 1213366: Verify sort options (2 steps)
   - ... and 9 more

4. **Store with Mapping:**
   - All 12 test cases stored in ChromaDB
   - Linked to story EAG-3010
   - Can filter by story later

---

## Benefits Over Regular Test Plan Fetch

| Feature | Regular Fetch | Story Mapping |
|---------|---------------|---------------|
| Scope | Entire test plan | Specific suite only |
| Traceability | No story link | Linked to JIRA story |
| Filtering | By plan ID only | By story or suite ID |
| Use Case | General testing | Story-specific testing |

---

## Future Enhancements

🔮 **Planned Features:**
- Filter ChromaDB Viewer by story key
- Auto-link via Xray API (when available)
- Bulk mapping (multiple stories at once)
- Export mapping report
- Story coverage dashboard

---

## Troubleshooting

**Q: I don't know my Test Suite ID**  
A: Check the URL when viewing a test suite in Azure DevOps, or use the API to list all suites.

**Q: Can I map multiple suites to one story?**  
A: Yes! Just run the mapping process multiple times with different suite IDs.

**Q: Does this replace the regular Test Plan fetch?**  
A: No! Both features work independently. Use whichever fits your workflow.

**Q: What if I don't have a JIRA story?**  
A: Use the regular "Azure DevOps Test Cases" tab instead.

---

## Technical Details

**New Function:** `display_story_test_suite_mapping_section()`  
**Storage Function:** `store_test_cases_with_story()`  
**Location:** `app.py` line 1291+  
**ChromaDB Function:** `chroma_storage.py` line 272+  

---

**Happy Testing! 🚀**
