# ✅ AI Test Case Generation - Complete Implementation

## 🎯 What You Asked For

> "If I give story ID, we need to retrieve the story details and store in database, then based on this story we need to find the similar stories and retrieve the test cases and then generate the test cases for the new story and then store it in database if user approves it"

## ✅ IMPLEMENTED! Here's How It Works:

---

## 🔄 Complete Workflow

```
1. User Enters Story ID (e.g., AGRDIG-3500)
    ↓
2. Fetch Story from Jira
   - Get story title, description, acceptance criteria
    ↓
3. Store Story in ChromaDB
   - Story becomes searchable via vector embeddings
    ↓
4. Find Similar Stories
   - ChromaDB vector search finds top 5 similar stories
    ↓
5. Retrieve Test Cases
   - Get all test cases from similar stories
    ↓
6. Generate Test Cases with AI
   - Azure OpenAI GPT-4 generates new test cases
   - Based on patterns from similar stories
    ↓
7. User Reviews Generated Tests
   - Approve/reject each test case
   - Edit if needed (coming soon)
    ↓
8. Store Approved Tests in ChromaDB
   - Only approved tests are saved
    ↓
9. Complete! Tests available for future generations
```

---

## 📁 Files Created

| File | Purpose |
|------|---------|
| **`ai_test_generator.py`** | AI service - Azure OpenAI integration |
| **`ai_workflow.py`** | Complete workflow orchestrator |
| **`app.py`** (updated) | New "🤖 AI Test Generator" tab in UI |

---

## 🚀 How to Use

### **Step 1: Open the App**

```bash
streamlit run app.py
```

### **Step 2: Navigate to AI Test Generator Tab**

Click on **"🤖 AI Test Generator"** tab

### **Step 3: Enter Story ID**

- **Story ID:** `AGRDIG-3500` (example)
- **Similar Stories:** `5` (how many similar stories to find)
- **Test Cases to Generate:** `5` (how many tests to create)

### **Step 4: Click "Generate Test Cases"**

The system will:
1. ✅ Fetch story from Jira
2. ✅ Store in ChromaDB
3. ✅ Find 5 similar stories
4. ✅ Get test cases from similar stories
5. ✅ Generate 5 new test cases using AI

### **Step 5: Review Generated Tests**

You'll see:
- **Story Information** (title, status, priority)
- **Similar Stories Used** (with similarity scores)
- **Generated Test Cases** (expandable sections)

Each test case shows:
- Test case title
- All test steps (Action, Data, Expected Result)
- Approve checkbox
- Edit button (coming soon)

### **Step 6: Approve Tests**

- Check/uncheck "Approve" for each test case
- Only approved tests will be stored

### **Step 7: Store Approved Tests**

Click **"💾 Store Approved Tests"**

Tests are saved to ChromaDB and available for:
- Viewing in ChromaDB Viewer
- Future AI generations as examples

---

## 🎨 UI Features

### **Input Controls:**

- **Story ID** - Enter Jira story ID
- **Similar Stories** - Number of similar stories (1-10)
- **Test Cases to Generate** - Number of tests (1-20)

### **Generated Tests Display:**

- ✨ Expandable test case cards
- 📊 Test steps table
- ✅ Approve checkbox per test
- ✏️ Edit button (placeholder)
- 🔄 Regenerate all button
- 💾 Store approved tests button

### **Information Display:**

- 📖 Story details (ID, title, status, priority)
- 🤖 AI model used
- 📊 Tokens consumed
- 🔍 Similar stories with similarity scores

---

## 🔧 Technical Details

### **AI Service (`ai_test_generator.py`):**

**Class:** `AITestGenerator`

**Methods:**
- `generate_test_cases()` - Main generation method
- `_build_system_prompt()` - Creates AI role/guidelines
- `_build_user_prompt()` - Builds prompt with context

**Configuration:**
```python
# Uses environment variables from .env
AZURE_OPENAI_ENDPOINT=https://agr-openai-dev-eu2.openai.azure.com
AZURE_OPENAI_KEY=your-key
AZURE_OPENAI_DEPLOYMENT=gpt-5.2
AZURE_OPENAI_API_VERSION=2024-02-15-preview
```

### **Workflow Service (`ai_workflow.py`):**

**Class:** `AITestGenerationWorkflow`

**Methods:**
- `generate_tests_for_story()` - Complete generation workflow
- `store_approved_tests()` - Store approved tests in ChromaDB

**Services Used:**
- `JiraService` - Fetch stories from Jira
- `ChromaTestCaseStorage` - ChromaDB operations
- `AITestGenerator` - AI generation

---

## 📊 Example Output

### **Generated Test Case Example:**

```
Test Case 1: Verify Carousel Display and Functionality

Step 1:
  Action: Navigate to the homepage
  Data: https://example.com
  Expected Result: Homepage loads successfully with all components visible

Step 2:
  Action: Locate the carousel component on the page
  Data: CSS selector: .carousel-component
  Expected Result: Carousel component is visible and contains multiple items

Step 3:
  Action: Verify the carousel header displays the configured title
  Data: Check header text element
  Expected Result: Header displays "Shop the Latest Collection" as configured

Step 4:
  Action: Click the right navigation arrow
  Data: Click > button
  Expected Result: Carousel scrolls to show next set of items smoothly

Step 5:
  Action: Verify the "peek" effect at the carousel edge
  Data: Check right edge of carousel
  Expected Result: Partial view of next item visible to indicate more content
```

---

## 🎯 AI Prompt Structure

### **System Prompt:**

```
You are an expert QA Engineer with 10+ years of experience...

Guidelines:
1. Generate clear, executable test cases
2. Cover positive, negative, and edge cases
3. Include Action, Data, Expected Result for each step
4. Base on similar stories but adapt to new story
...
```

### **User Prompt:**

```
Generate 5 comprehensive test cases for:

NEW STORY:
Story ID: AGRDIG-3500
Title: Carousel Component
Description: ...
Acceptance Criteria: ...

SIMILAR STORIES (for reference):
1. AGRDIG-3400: Similar carousel implementation
   Test Cases:
   - Test 1: Verify navigation
   - Test 2: Test responsiveness
...

Generate test cases in JSON format...
```

---

## 💡 Key Features

### **1. Vector Search Integration** ✅
- Uses ChromaDB embeddings
- Finds semantically similar stories
- Returns similarity scores

### **2. Context-Aware Generation** ✅
- AI sees:
  - New story details
  - Similar stories
  - Existing test patterns
- Adapts examples to new story

### **3. Structured Output** ✅
- JSON format enforced
- Consistent test case structure
- Easy to parse and display

### **4. User Control** ✅
- Review all generated tests
- Approve/reject individually
- Store only approved tests

### **5. Feedback Loop** ✅
- Stored tests become examples
- Improves future generations
- Builds knowledge base over time

---

## 🧪 Testing

### **Test the AI Generator:**

```bash
python ai_test_generator.py
```

### **Test the Complete Workflow:**

```bash
python ai_workflow.py
```

### **Test in UI:**

1. Run Streamlit app
2. Go to "🤖 AI Test Generator" tab
3. Enter a story ID (e.g., AGRDIG-2953)
4. Click "Generate Test Cases"
5. Review and approve tests
6. Store in ChromaDB

---

## 📈 Workflow Steps Tracking

The workflow tracks each step:

```
Step 1: Fetch Story - ✅ Success
Step 2: Store Story - ✅ Success  
Step 3: Find Similar Stories - ✅ Success (Found 5)
Step 4: Retrieve Test Cases - ✅ Success (Retrieved 12)
Step 5: Generate Test Cases - ✅ Success (Generated 5, Used 2500 tokens)
```

---

## ✅ Summary

**What's Implemented:**

✅ Fetch story from Jira by ID  
✅ Store story in ChromaDB  
✅ Find similar stories (vector search)  
✅ Retrieve test cases from similar stories  
✅ Generate new test cases using AI  
✅ Display for user review  
✅ Approve/reject mechanism  
✅ Store approved tests in ChromaDB  
✅ Complete UI in Streamlit  
✅ Error handling and progress tracking  

**Ready to Use:** 🚀 YES!

**Next Steps:**
1. Test with real story IDs
2. Review generated test quality
3. Refine prompts if needed
4. Add edit functionality (optional)

---

**Your exact workflow is now implemented and ready!** 🎉
