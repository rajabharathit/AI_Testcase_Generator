# 🗄️ ChromaDB Storage Structure

## 📊 Overview

**Total Collections (Tables): 2**

---

## 📋 Collection 1: `stories`

### **Purpose:** Store JIRA user stories

### **Structure:**

| Field Name | Type | Description | Example |
|------------|------|-------------|---------|
| **id** | String (Primary Key) | Story Key | `AGRDIG-3413` |
| **document** | Text | Full story text for embedding | `Story: User login... Description: As a user...` |
| **metadata** | JSON Object | Story details | See below ↓ |

### **Metadata Fields:**

```json
{
  "story_key": "AGRDIG-3413",
  "title": "User can login to the system",
  "description": "As a user, I want to login so that I can access my account",
  "acceptance_criteria": "AC1: User can enter username\nAC2: User can enter password",
  "status": "In Progress",
  "priority": "High",
  "labels": "authentication,security",
  "epic_link": "EPIC-100",
  "assignee": "john.doe@example.com",
  "test_case_count": "5",
  "created_date": "2024-01-15",
  "updated_date": "2024-01-20"
}
```

### **Sample Data:**

| id | story_key | title | description | test_case_count |
|----|-----------|-------|-------------|-----------------|
| AGRDIG-3413 | AGRDIG-3413 | Carousel Component | Test carousel functionality | 2 |
| AGRDIG-3414 | AGRDIG-3414 | User Login | User authentication feature | 3 |
| AGRDIG-3415 | AGRDIG-3415 | Payment Gateway | Process payments | 5 |

---

## 📋 Collection 2: `test_cases_v2`

### **Purpose:** Store test cases with ALL STEPS in ONE ROW

### **Structure:**

| Field Name | Type | Description | Example |
|------------|------|-------------|---------|
| **id** | String (Primary Key) | Test Case Key | `AGRDIG-3413_TC001` |
| **document** | Text | Test case text for embedding | `Test: Verify carousel... Summary: Check carousel navigation...` |
| **metadata** | JSON Object | Test case details + **ALL STEPS** | See below ↓ |

### **Metadata Fields:**

```json
{
  "test_key": "AGRDIG-3413_TC001",
  "story_key": "AGRDIG-3413",              ← Foreign Key to stories
  "summary": "Verify carousel navigation",
  "test_type": "Manual",
  "status": "Active",
  "priority": "High",
  "step_count": "3",                        ← Total number of steps
  "steps_json": "[                          ← ALL STEPS IN THIS FIELD!
    {
      \"Step\": 1,
      \"Action\": \"Navigate to URL\",
      \"Data\": \"https://example.com\",
      \"Expected Result\": \"User should be navigated to the homepage\"
    },
    {
      \"Step\": 2,
      \"Action\": \"Navigate to a page containing a carousel component\",
      \"Data\": \"\",
      \"Expected Result\": \"Page should load with carousel component visible\"
    },
    {
      \"Step\": 3,
      \"Action\": \"Verify the carousel header displays a title\",
      \"Data\": \"\",
      \"Expected Result\": \"Carousel header should display configured title\"
    }
  ]",
  "created_date": "2024-01-15T10:30:00",
  "updated_date": "2024-01-20T14:45:00"
}
```

### **Sample Data:**

| id | test_key | story_key | summary | step_count | steps_json (ALL STEPS) |
|----|----------|-----------|---------|------------|------------------------|
| TC001 | AGRDIG-3413_TC001 | AGRDIG-3413 | Verify carousel | 3 | `[{Step:1,Action:"...",...},{Step:2,...},{Step:3,...}]` |
| TC002 | AGRDIG-3413_TC002 | AGRDIG-3413 | Test navigation | 2 | `[{Step:1,Action:"...",...},{Step:2,...}]` |
| TC003 | AGRDIG-3414_TC001 | AGRDIG-3414 | Login with valid credentials | 4 | `[{Step:1,...},{Step:2,...},{Step:3,...},{Step:4,...}]` |

---

## 🔗 Relationships

```
┌─────────────────────────────────────────────┐
│         TABLE 1: stories                    │
│  ┌────────────┬──────────────────────────┐  │
│  │ story_key  │ title                    │  │
│  ├────────────┼──────────────────────────┤  │
│  │ AGRDIG-001 │ User Login               │  │
│  │ AGRDIG-002 │ Payment Gateway          │  │
│  │ AGRDIG-003 │ Carousel Component       │  │
│  └────────────┴──────────────────────────┘  │
└───────────┬─────────────────────────────────┘
            │
            │ (1 to many)
            │
            ▼
┌───────────────────────────────────────────────────────────────────┐
│              TABLE 2: test_cases_v2                               │
│  ┌───────────┬────────────┬─────────────┬──────┬───────────────┐ │
│  │ test_key  │ story_key  │ summary     │ steps│ steps_json    │ │
│  │           │    (FK)    │             │ count│ (ALL STEPS!)  │ │
│  ├───────────┼────────────┼─────────────┼──────┼───────────────┤ │
│  │ TC-001    │ AGRDIG-001 │ Valid login │  3   │ [{...},{...}] │ │
│  │ TC-002    │ AGRDIG-001 │ Invalid pwd │  2   │ [{...},{...}] │ │
│  │ TC-003    │ AGRDIG-002 │ Process pay │  5   │ [{...},...{}] │ │
│  │ TC-004    │ AGRDIG-003 │ Carousel    │  4   │ [{...},...{}] │ │
│  └───────────┴────────────┴─────────────┴──────┴───────────────┘ │
└───────────────────────────────────────────────────────────────────┘
```

---

## 🎯 Key Points

### ✅ **Total Tables (Collections): 2**

1. **`stories`** - Stores user stories
2. **`test_cases_v2`** - Stores test cases with **ALL STEPS IN ONE ROW**

### ✅ **No Separate Steps Table!**

- ❌ **OLD:** 3 tables (stories, test_cases, test_steps)
- ✅ **NEW:** 2 tables (stories, test_cases_v2 with steps_json)

### ✅ **All Steps in One Row**

Each test case row contains:
- Basic test info (test_key, summary, etc.)
- **`steps_json`** field with ALL steps as a JSON array

### ✅ **Example:**

One row in `test_cases_v2`:
```
test_key: TC-001
story_key: AGRDIG-3413
summary: Verify carousel navigation
step_count: 3
steps_json: [
  {Step: 1, Action: "Navigate to URL", Data: "...", Expected Result: "..."},
  {Step: 2, Action: "Click carousel", Data: "...", Expected Result: "..."},
  {Step: 3, Action: "Verify title", Data: "...", Expected Result: "..."}
]
```

**All 3 steps are stored in the `steps_json` field of this ONE ROW!**

---

## 📊 Storage Comparison

### **Before (3-Collection):**

```
stories table: 100 rows
test_cases table: 500 rows
test_steps table: 2500 rows (separate row for each step!)
─────────────────────────────
Total rows: 3100
```

### **After (2-Collection with JSON):**

```
stories table: 100 rows
test_cases_v2 table: 500 rows (with steps_json containing all steps)
─────────────────────────────
Total rows: 600
```

**Benefits:**
- ✅ Simpler structure (2 tables instead of 3)
- ✅ All steps in one row (easier to retrieve complete test)
- ✅ Fewer total rows
- ✅ Better performance

---

## 🔍 How to Query

### **Get All Stories:**
```python
stories = storage.get_all_stories()
# Returns list of all stories
```

### **Get Test Cases for a Story:**
```python
tests = storage.get_test_cases_by_story('AGRDIG-3413')
# Returns all test cases for story AGRDIG-3413
# Each test case includes 'steps' field with all steps parsed from JSON
```

### **Get Single Test Case:**
```python
test = storage.get_test_case_by_key('TC-001')
# Returns:
# {
#   'test_key': 'TC-001',
#   'summary': 'Verify carousel',
#   'steps': [
#     {Step: 1, Action: "...", ...},
#     {Step: 2, Action: "...", ...}
#   ]
# }
```

**Steps are automatically parsed from JSON when you retrieve test cases!**

---

## ✅ Summary

| Aspect | Details |
|--------|---------|
| **Total Tables** | 2 (stories, test_cases_v2) |
| **Story Storage** | One row per story in `stories` table |
| **Test Case Storage** | One row per test case in `test_cases_v2` table |
| **Test Steps Storage** | **ALL steps in ONE ROW** in `steps_json` field |
| **Relationship** | test_cases_v2.story_key → stories.story_key |
| **Storage Format** | JSON array in metadata |

**This is exactly what you requested: All test steps in ONE ROW!** ✅
