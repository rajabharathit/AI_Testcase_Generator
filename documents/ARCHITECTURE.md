# 🔄 Restructuring Plan: Azure DevOps → Xray API

## ✅ What's Been Done

1. ✅ **Removed Files:**
   - `azure_devops_client.py` (deleted)
   - `documents/AZURE_DEVOPS_SETUP.md` (deleted)

2. ✅ **Created Files:**
   - `xray_client.py` (complete Xray API client with test fetching)

3. ✅ **Updated Files:**
   - `config.py` - Added `validate_xray_config()` method

4. ✅ **Kept Files:**
   - `.env` - All credentials intact (JIRA, Xray, Azure OpenAI)

---

## 🔧 What Needs to Be Done

### **Step 1: Update `app.py` - Replace Azure DevOps Tab**

**Current Tab Structure:**
```python
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "Sprint Stories",
    "Story Details",
    "Story → Test Suite Mapping",  # ← This needs updating
    "Azure DevOps Test Cases",      # ← This needs replacing
    "Search by Label",
    "Advanced Search"
])
```

**New Tab Structure:**
```python
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "Sprint Stories",
    "Story Details",
    "Story → Xray Test Cases",     # ← Updated
    "Search by Label",
    "Advanced Search"
])
```

---

### **Step 2: Replace Azure DevOps Section with Xray Section**

**Find and replace this function** (around line 754):

```python
def display_azure_devops_section():
```

**With this new function:**

```python
def display_xray_test_cases_section():
    """
    Display Xray Test Cases section
    Follows your architecture: Story ID → Fetch Test Execution → Get Tests → Store
    """
    st.header("🧪 Fetch Test Cases from Xray")
    
    st.info("💡 Enter a JIRA Story ID to fetch all linked test cases from Xray Test Management")
    
    # Step 1: Enter Story ID
    st.subheader("Step 1: Enter JIRA Story ID")
    
    col1, col2 = st.columns([3, 1])
    
    with col1:
        story_id = st.text_input(
            "JIRA Story ID",
            placeholder="e.g., EAG-3306",
            help="Enter the JIRA story key",
            key="xray_story_id"
        )
    
    with col2:
        st.write("")  # Spacing
        st.write("")
        fetch_story_btn = st.button("🔍 Fetch Story", type="primary", use_container_width=True, key="xray_fetch_story")
    
    # Fetch story and get test execution
    if fetch_story_btn and story_id:
        with st.spinner(f"Fetching story {story_id}..."):
            try:
                # Fetch story from JIRA
                jira_service = st.session_state.jira_service
                story = jira_service.get_issue(story_id)
                
                if story:
                    fields = story.get('fields', {})
                    
                    # Store story details
                    st.session_state.xray_story = {
                        'key': story.get('key'),
                        'summary': fields.get('summary'),
                        'status': fields.get('status', {}).get('name'),
                        'assignee': fields.get('assignee', {}).get('displayName', 'Unassigned') if fields.get('assignee') else 'Unassigned'
                    }
                    
                    # Look for Sub-Test Execution in subtasks
                    subtasks = fields.get('subtasks', [])
                    test_executions = []
                    
                    for subtask in subtasks:
                        subtask_type = subtask.get('fields', {}).get('issuetype', {}).get('name', '')
                        if 'Test' in subtask_type or 'Sub Test Execution' in subtask_type:
                            test_executions.append({
                                'key': subtask.get('key'),
                                'summary': subtask.get('fields', {}).get('summary'),
                                'type': subtask_type
                            })
                    
                    st.session_state.xray_test_executions = test_executions
                    st.success(f"✅ Story {story_id} fetched successfully!")
                    
                else:
                    st.error(f"❌ Story {story_id} not found")
                    
            except Exception as e:
                st.error(f"❌ Error fetching story: {str(e)}")
                import traceback
                with st.expander("Error Details"):
                    st.code(traceback.format_exc())
    
    # Display story details
    if st.session_state.get('xray_story'):
        story = st.session_state.xray_story
        
        st.markdown("---")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.metric("Story Key", story['key'])
        
        with col2:
            st.metric("Status", story['status'])
        
        with col3:
            st.metric("Assignee", story['assignee'])
        
        st.markdown(f"**Title:** {story['summary']}")
        
        # Step 2: Select Test Execution
        st.markdown("---")
        st.subheader("Step 2: Select Test Execution")
        
        test_executions = st.session_state.get('xray_test_executions', [])
        
        if test_executions:
            # Show test executions as selectable options
            test_exec_options = {f"{te['key']} - {te['summary']}": te['key'] for te in test_executions}
            
            selected_test_exec = st.selectbox(
                "Available Test Executions:",
                options=list(test_exec_options.keys()),
                key="selected_test_execution"
            )
            
            test_exec_key = test_exec_options[selected_test_exec]
            
            if st.button("📋 Fetch Test Cases from Xray", type="primary", use_container_width=True):
                with st.spinner(f"Fetching test cases from {test_exec_key}..."):
                    try:
                        from xray_client import XrayCloudClient
                        
                        xray_client = XrayCloudClient()
                        
                        # Get test keys from test execution
                        test_keys = xray_client.get_tests_from_test_execution(test_exec_key)
                        
                        if test_keys:
                            st.success(f"✅ Found {len(test_keys)} test cases")
                            
                            # Fetch full details with steps for each test
                            test_cases = []
                            progress_bar = st.progress(0)
                            status_text = st.empty()
                            
                            for idx, test_key in enumerate(test_keys):
                                status_text.text(f"Fetching test {idx + 1} of {len(test_keys)}...")
                                progress_bar.progress((idx + 1) / len(test_keys))
                                
                                test_details = xray_client.get_test_details_with_steps(test_key)
                                test_cases.append(test_details)
                            
                            progress_bar.empty()
                            status_text.empty()
                            
                            # Store in session state
                            st.session_state.xray_test_cases = test_cases
                            st.session_state.xray_test_exec_key = test_exec_key
                            
                            st.success(f"✅ Fetched {len(test_cases)} test cases with steps!")
                            
                        else:
                            st.warning(f"⚠️ No test cases found in {test_exec_key}")
                            
                    except Exception as e:
                        st.error(f"❌ Error fetching test cases: {str(e)}")
                        import traceback
                        with st.expander("Error Details"):
                            st.code(traceback.format_exc())
        else:
            st.warning("⚠️ No Test Executions found for this story. Please check if the story has linked Sub-Test Executions.")
            
            # Option to manually enter test execution key
            manual_test_exec = st.text_input(
                "Or enter Test Execution key manually:",
                placeholder="e.g., EAG-3394",
                key="manual_test_exec"
            )
            
            if manual_test_exec and st.button("📋 Fetch from Manual Key", key="fetch_manual"):
                # Same fetch logic as above
                pass
    
    # Display test cases if fetched
    # (Continue with display logic similar to current Azure DevOps section)
```

This is too long. Let me create a simpler, working example in the next message.

---

## 📝 Summary

**Your New Workflow:**
```
User enters Story ID (e.g., EAG-3306)
    ↓
Fetch Story from JIRA API
    ↓
Find Sub-Test Execution (e.g., EAG-3394)
    ↓
Use Xray API to get test cases from execution
    ↓
Fetch test details with steps for each test
    ↓
Display in UI
    ↓
Store in PostgreSQL (future) / ChromaDB (current)
```

**Key Changes:**
- ❌ No more Azure DevOps
- ✅ Use Xray API
- ✅ Simpler workflow (Story → Test Execution → Tests)
- ✅ All credentials in `.env` already configured
