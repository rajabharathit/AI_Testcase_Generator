# 📖 Story to Test Cases - Automatic Feature

**Date:** 2026-07-16  
**Status:** ✅ **IMPLEMENTED**

---

## 🎯 Overview

The **Story to Test Cases** feature automatically finds and fetches test cases by simply entering a Story ID. The app automatically:
1. Fetches the story from JIRA
2. Finds linked Test Executions (Sub-Test Executions)
3. Fetches all test cases from the Test Execution
4. Displays everything with one click!

---

## 🚀 How It Works

### **Old Way (Manual):**
```
1. Find Story ID in JIRA: EAG-3306
2. Open the story
3. Find Sub-Test Execution: EAG-3394
4. Copy the Test Execution ID
5. Enter Test Execution ID in app
6. Click Fetch
```

### **New Way (Automatic):**
```
1. Enter Story ID: EAG-3306
2. Click "🔍 Fetch Test Cases"
3. Done! ✅
```

---

## 📋 Step-by-Step Guide

### **Step 1: Enter Story ID**

1. Go to **"Xray Test Cases"** tab
2. Enter your Story ID in the input field:
   ```
   Story ID: EAG-3306
   ```

### **Step 2: Click Fetch**

Click the **"🔍 Fetch Test Cases"** button

### **Step 3: Automatic Discovery**

The app will:
- ✅ Fetch story `EAG-3306` from JIRA
- ✅ Display story title and details
- ✅ Find all linked Sub-Test Executions
- ✅ Show: "📋 Found 1 Test Execution(s): EAG-3394 - Sub Test Execution"
- ✅ Automatically fetch test cases from `EAG-3394`

### **Step 4: View Results**

See all test cases displayed:
```
📖 Story: EAG-3306
Design Static error pages for 4xx and 5xx error codes

────────────────────────────────────────────────
Test Execution | Total Test Cases | Total Steps | View ChromaDB
   EAG-3394    |        13        |      26     | [📊 View]
────────────────────────────────────────────────
[Test Cases Table]
────────────────────────────────────────────────
[📥 Download Excel]  [💾 Store in ChromaDB]
```

---

## 🎯 Example

### **Input:**
```
Story ID: EAG-3306
```

### **Process:**
```
1. Fetching story EAG-3306...
   ✅ Story EAG-3306 found: Design Static error pages for 4xx and 5xx error codes

2. Looking for Test Executions...
   📋 Found 1 Test Execution(s):
   • EAG-3394 - Sub Test Execution

3. Fetching test cases from EAG-3394...
   Fetching test 1 of 13: EAG-3381
   Fetching test 2 of 13: EAG-3382
   ...
   ✅ Successfully fetched 13 test cases from Test Execution EAG-3394
```

### **Output:**
- Story info displayed at top
- 13 test cases with all steps
- Excel export with Story ID in column
- ChromaDB storage with story linking

---

## 🔍 What the App Looks For

The app searches for **Sub-Test Executions** in the story's subtasks:

**Subtask Types Detected:**
- "Test"
- "Sub Test Execution"
- Any type containing "Test" in the name

**Example JIRA Structure:**
```
Story: EAG-3306 - Design Static error pages
├── Subtask: EAG-3521 - Create static error page (Work)
├── Subtask: EAG-3532 - Code review (Work)
└── Sub-Test Execution: EAG-3394 ✅ (Detected!)
    ├── Test: EAG-3381
    ├── Test: EAG-3382
    └── ... (13 tests total)
```

---

## 📊 Display Changes

### **1. Story Information Section**
```
📖 Story: EAG-3306
Design Static error pages for 4xx and 5xx error codes
```

### **2. Metrics Section**
```
Test Execution | Total Test Cases | Total Steps | View ChromaDB
   EAG-3394    |        13        |      26     | [📊 View]
```

### **3. Excel Export**
The Story ID is now included in the Excel file:

| RecID | Story ID | Test Case ID | Title | Step # | Action | Expected Result |
|-------|----------|--------------|-------|--------|--------|-----------------|
| 1     | EAG-3306 | EAG-3381     | Verify 404 Error | 1 | Navigate... | Page displayed |

---

## ⚠️ Troubleshooting

### **Issue: "No Test Executions found"**

**Cause:** The story doesn't have any Sub-Test Execution subtasks linked.

**Solution:**
1. Open the story in JIRA
2. Check the **Subtasks** section
3. Verify there's a "Sub-Test Execution" subtask
4. If not, create one or ask your QA team

**Example:**
```
⚠️ No Test Executions found linked to story EAG-3306
💡 Make sure the story has Sub-Test Execution subtasks linked to it.
```

### **Issue: "Story not found"**

**Cause:** Invalid Story ID or no access permissions.

**Solution:**
1. Verify the Story ID is correct (e.g., `EAG-3306`)
2. Check you have permission to view the story in JIRA
3. Ensure JIRA credentials are configured correctly

---

## ✨ Benefits

| Feature | Old Way | New Way |
|---------|---------|---------|
| **Steps** | 6 manual steps | 2 steps (enter ID, click) |
| **Time** | ~2 minutes | ~10 seconds |
| **Errors** | Easy to copy wrong ID | Automatic |
| **Context** | No story info | Story info displayed |
| **Excel Export** | No story link | Story ID included |

---

## 🔄 Multiple Test Executions

If a story has **multiple Test Executions**, the app will:
1. List all found Test Executions
2. Automatically use the **first one**
3. Display which one is being used

**Example:**
```
📋 Found 2 Test Execution(s):
  • EAG-3394 - Sub Test Execution (QA)
  • EAG-3395 - Sub Test Execution (Regression)

Using: EAG-3394
```

---

## 📝 Summary

**What Changed:**
- ✅ Input field: "Test Execution ID" → "Story ID"
- ✅ Automatic discovery of Test Executions
- ✅ Story information displayed at top
- ✅ Story ID included in Excel exports
- ✅ Better user experience

**Workflow:**
```
Story ID → Fetch Story → Find Test Executions → Fetch Test Cases → Display
```

**One input, automatic everything!** 🎉

---

**Last Updated:** 2026-07-16
