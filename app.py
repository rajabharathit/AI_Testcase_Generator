"""
Jira Test Case Generator - Streamlit UI
Main application entry point
"""
import streamlit as st
import pandas as pd
from jira_service import JiraService
from config import Config
from typing import Dict, List, Any
import time
import warnings
import logging

# ANSI color codes for console output
class Colors:
    GREEN = '\033[92m'
    CYAN = '\033[96m'
    YELLOW = '\033[93m'
    RESET = '\033[0m'

# Suppress Arrow serialization warnings (expected behavior for mixed-type columns)
warnings.filterwarnings('ignore', category=UserWarning, module='streamlit.dataframe_util')
logging.getLogger('streamlit.dataframe_util').setLevel(logging.ERROR)

# Page configuration
st.set_page_config(
    page_title="AI Test Case Generator",
    layout="wide",
    initial_sidebar_state="collapsed"
)




def parse_adf_to_text(adf_content: Dict[str, Any]) -> str:
    """
    Parse Atlassian Document Format (ADF) to readable text

    Args:
        adf_content: ADF JSON structure

    Returns:
        Formatted text string
    """
    if not adf_content:
        return ""

    if not isinstance(adf_content, dict):
        return str(adf_content)

    # Check if it's already a valid ADF document
    if adf_content.get("type")!= "doc" and "content" not in adf_content:
        # Try to extract meaningful text from unknown structure
        if "text" in adf_content:
            return str(adf_content.get("text"))
        return str(adf_content)

    def parse_node(node: Dict[str, Any], level: int = 0, list_index: int = None) -> str:
        """Recursively parse ADF nodes"""
        if not node:
            return ""

        if not isinstance(node, dict):
            return str(node)

        node_type = node.get("type", "")
        content = node.get("content", [])
        text = node.get("text", "")
        attrs = node.get("attrs", {})
        marks = node.get("marks", [])

        result = ""

        # Handle different node types
        if node_type == "doc":
            # Document root
            for child in content:
                result += parse_node(child, level)

        elif node_type == "paragraph":
            # Paragraph
            for child in content:
                result += parse_node(child, level)
            result += "\n\n"

        elif node_type == "text":
            # Plain text with optional marks (bold, italic, etc.)
            formatted_text = text

            # Apply text formatting based on marks
            for mark in marks:
                mark_type = mark.get("type", "")
                if mark_type == "strong":
                    formatted_text = f"**{formatted_text}**"
                elif mark_type == "em":
                    formatted_text = f"*{formatted_text}*"
                elif mark_type == "code":
                    formatted_text = f"`{formatted_text}`"
                elif mark_type == "link":
                    href = mark.get("attrs", {}).get("href", "")
                    formatted_text = f"[{formatted_text}]({href})"

            result += formatted_text

        elif node_type == "heading":
            # Heading
            heading_level = attrs.get("level", 1)
            heading_text = ""
            for child in content:
                heading_text += parse_node(child, level)
            result += f"{'#' * heading_level} {heading_text.strip()}\n\n"

        elif node_type == "bulletList":
            # Bullet list
            for child in content:
                result += parse_node(child, level)

        elif node_type == "orderedList":
            # Ordered list
            for idx, child in enumerate(content, 1):
                result += parse_node(child, level, idx)

        elif node_type == "listItem":
            # List item
            item_text = ""
            for child in content:
                item_text += parse_node(child, level + 1)
            indent = " " * level
            # Use numbered list if list_index provided, otherwise bullet
            if list_index is not None:
                result += f"{indent}{list_index}. {item_text.strip()}\n"
            else:
                result += f"{indent}• {item_text.strip()}\n"

        elif node_type == "codeBlock":
            # Code block
            code_text = ""
            for child in content:
                code_text += parse_node(child, level)
            language = attrs.get("language", "")
            result += f"```{language}\n{code_text.strip()}\n```\n\n"

        elif node_type == "blockquote":
            # Blockquote
            quote_text = ""
            for child in content:
                quote_text += parse_node(child, level)
            result += f"> {quote_text.strip()}\n\n"

        elif node_type == "hardBreak":
            # Line break
            result += "\n"

        elif node_type == "rule":
            # Horizontal rule
            result += "---\n\n"

        elif node_type == "mention":
            # User mention
            mention_text = attrs.get("text", "@user")
            result += mention_text

        elif node_type == "emoji":
            # Emoji
            emoji_text = attrs.get("text", attrs.get("shortName", ""))
            result += emoji_text

        elif node_type == "inlineCard" or node_type == "blockCard":
            # Link card - check if it's an attachment or external link
            url = attrs.get("url", "")
            # Skip attachment links, keep external links
            if url and "/attachment/" not in url and "/rest/api/" not in url:
                result += f"[{url}]({url})\n\n"
            # Otherwise skip (it's an internal attachment reference)

        elif node_type == "media" or node_type == "mediaGroup" or node_type == "mediaSingle":
            # Media/attachment - skip completely as we only want text content
            pass

        elif node_type == "table":
            # Table - skip complex rendering for now
            result += "\n[Table content not displayed]\n\n"

        elif node_type == "panel":
            # Panel (info box, warning box, etc.)
            panel_type = attrs.get("panelType", "info")
            panel_text = ""
            for child in content:
                panel_text += parse_node(child, level)
            # Add emoji based on panel type
            panel_emoji = {"info": "", "note": "", "warning": "", "error": "", "success": ""}
            emoji = panel_emoji.get(panel_type, "")
            result += f"{emoji} {panel_text.strip()}\n\n"

        elif node_type == "expand":
            # Expandable section
            title = attrs.get("title", "Details")
            expand_text = ""
            for child in content:
                expand_text += parse_node(child, level)
            result += f"▶ {title}\n{expand_text}\n"

        elif node_type == "taskList":
            # Task list
            for child in content:
                result += parse_node(child, level)

        elif node_type == "taskItem":
            # Task item (checkbox)
            checked = attrs.get("state") == "DONE"
            checkbox = "[x]" if checked else "[ ]"
            task_text = ""
            for child in content:
                task_text += parse_node(child, level)
            result += f"{checkbox} {task_text.strip()}\n"

        else:
            # Unknown node type - try to process content if it exists
            if content:
                for child in content:
                    result += parse_node(child, level)

        return result

    try:
        return parse_node(adf_content).strip()
    except Exception as e:
        return f"Error parsing description: {str(e)}\n\nRaw content: {str(adf_content)}"


def initialize_session_state():
    """Initialize session state variables"""
    if 'jira_service' not in st.session_state:
        st.session_state.jira_service = None
    if 'sprint_data' not in st.session_state:
        st.session_state.sprint_data = None
    if 'issues_data' not in st.session_state:
        st.session_state.issues_data = None
    if 'selected_issue' not in st.session_state:
        st.session_state.selected_issue = None


def setup_jira_connection():
    """Automatically connect to Jira using credentials from Config, without showing any UI."""
    if st.session_state.jira_service is not None:
        return True

    jira_url = Config.JIRA_BASE_URL
    jira_email = Config.JIRA_EMAIL
    jira_token = Config.JIRA_API_TOKEN

    if jira_url and jira_email and jira_token:
        try:
            st.session_state.jira_service = JiraService(jira_url, jira_email, jira_token)
        except Exception as e:
            st.error(f"Failed to connect to Jira: {str(e)}")

    return st.session_state.jira_service is not None


def display_sprint_section(jira_service: JiraService):
    """Display sprint information section"""
    st.header("Sprint Stories")
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        sprint_id = st.number_input(
            "Sprint ID",
            min_value=1,
            step=1,
            help="Enter the Sprint ID to fetch stories"
        )
    
    with col2:
        st.write("") # Spacing
        st.write("") # Spacing
        fetch_sprint = st.button("Fetch Sprint Stories", type="primary")
    
    if fetch_sprint and sprint_id:
        with st.spinner("Fetching sprint data..."):
            try:
                # Get sprint details
                sprint_data = jira_service.get_sprint(int(sprint_id))
                st.session_state.sprint_data = sprint_data
                
                # Get sprint issues
                issues_response = jira_service.get_sprint_issues(
                    int(sprint_id),
                    max_results=100,
                    fields=["summary", "description", "status", "assignee", "priority", "issuetype"]
                )
                st.session_state.issues_data = issues_response.get("issues", [])
                
                st.success(f"Fetched {len(st.session_state.issues_data)} stories from sprint")
                
            except Exception as e:
                st.error(f"Error fetching sprint data: {str(e)}")
    
    # Display sprint info
    if st.session_state.sprint_data:
        sprint = st.session_state.sprint_data
        
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Sprint Name", sprint.get("name", "N/A"))
        with col2:
            st.metric("State", sprint.get("state", "N/A"))
        with col3:
            st.metric("Start Date", sprint.get("startDate", "N/A")[:10] if sprint.get("startDate") else "N/A")
        with col4:
            st.metric("End Date", sprint.get("endDate", "N/A")[:10] if sprint.get("endDate") else "N/A")
    
    # Display issues table
    if st.session_state.issues_data:
        st.subheader(f"Stories ({len(st.session_state.issues_data)} total)")
        
        # Prepare data for display
        issues_list = []
        for issue in st.session_state.issues_data:
            fields = issue.get("fields", {})
            issues_list.append({
                "Key": issue.get("key", ""),
                "Type": (fields.get("issuetype") or {}).get("name", ""),
                "Summary": fields.get("summary", ""),
                "Status": (fields.get("status") or {}).get("name", ""),
                "Priority": (fields.get("priority") or {}).get("name", "N/A"),
                "Assignee": (fields.get("assignee") or {}).get("displayName", "Unassigned")
            })
        
        df = pd.DataFrame(issues_list)

        # Add filters
        col1, col2, col3 = st.columns(3)

        with col1:
            filter_type = st.multiselect(
                "Filter by Type",
                options=df["Type"].unique().tolist(),
                default=df["Type"].unique().tolist()
            )

        with col2:
            filter_status = st.multiselect(
                "Filter by Status",
                options=df["Status"].unique().tolist(),
                default=df["Status"].unique().tolist()
            )

        with col3:
            filter_priority = st.multiselect(
                "Filter by Priority",
                options=df["Priority"].unique().tolist(),
                default=df["Priority"].unique().tolist()
            )

        # Apply filters
        filtered_df = df[
            (df["Type"].isin(filter_type)) &
            (df["Status"].isin(filter_status)) &
            (df["Priority"].isin(filter_priority))
        ]

        # Display table with clickable rows
        st.dataframe(
            filtered_df,
            width='stretch',
            hide_index=True,
            column_config={
                "Key": st.column_config.TextColumn("Issue Key", width="small"),
                "Type": st.column_config.TextColumn("Type", width="small"),
                "Summary": st.column_config.TextColumn("Summary", width="large"),
                "Status": st.column_config.TextColumn("Status", width="small"),
                "Priority": st.column_config.TextColumn("Priority", width="small"),
                "Assignee": st.column_config.TextColumn("Assignee", width="medium"),
            }
        )

        st.info(f" Showing {len(filtered_df)} of {len(df)} stories")


def display_issue_details_section(jira_service: JiraService):
    """Display issue details section"""
    st.header(" Story Details")

    st.info("**Tip:** Enter the full issue key including the project prefix (e.g., AGRDIG-3206)")

    col1, col2 = st.columns([2, 1])

    with col1:
        issue_key = st.text_input(
            "Issue Key",
            placeholder="e.g., AGRDIG-3206",
            help="Enter the full issue key including project prefix (e.g., AGRDIG-3206)"
        )

    with col2:
        st.write("") # Spacing
        st.write("") # Spacing
        fetch_issue = st.button("Fetch Story Details", type="primary")

    if fetch_issue and issue_key:
        with st.spinner("Fetching issue details..."):
            try:
                # Validate issue key format
                issue_key = issue_key.strip()
                if not issue_key:
                    st.error("Please enter an issue key")
                else:
                    # Fetch all fields to ensure we get custom fields like acceptance criteria
                    issue_data = jira_service.get_issue(
                        issue_key,
                        fields=None, # None means fetch all fields
                        expand=["renderedFields"]
                    )
                    st.session_state.selected_issue = issue_data
                    st.success(f"Fetched details for {issue_key}")

            except Exception as e:
                error_msg = str(e)
                if "404" in error_msg:
                    st.error(f"Issue not found: '{issue_key}'. Please check the issue key format (e.g., AGRDIG-3206)")
                elif "401" in error_msg or "403" in error_msg:
                    st.error(f"Authentication failed. Please check your Jira credentials.")
                else:
                    st.error(f"Error fetching issue: {error_msg}")

    # Display issue details
    if st.session_state.selected_issue:
        issue = st.session_state.selected_issue
        fields = issue.get("fields", {})

        # Header section
        col1, col2, col3 = st.columns([2, 1, 1])
        with col1:
            st.subheader(f"{issue.get('key', '')} - {fields.get('summary', '')}")
        with col2:
            status_name = (fields.get("status") or {}).get("name", "")
            st.markdown(f"**Status:**:blue[{status_name}]")
        with col3:
            priority_name = (fields.get("priority") or {}).get("name", "N/A")
            st.markdown(f"**Priority:**:orange[{priority_name}]")

        st.divider()

        # Metadata section
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Type", (fields.get("issuetype") or {}).get("name", "N/A"))
        with col2:
            st.metric("Reporter", (fields.get("reporter") or {}).get("displayName", "N/A"))
        with col3:
            st.metric("Assignee", (fields.get("assignee") or {}).get("displayName", "Unassigned"))
        with col4:
            created = fields.get("created", "")
            st.metric("Created", created[:10] if created else "N/A")

        st.divider()

        # Description section
        st.subheader("Description")
        description = fields.get("description")
        if description:
            # Check if it's ADF (Atlassian Document Format)
            if isinstance(description, dict):
                # Parse ADF to readable text
                parsed_description = parse_adf_to_text(description)
                st.markdown(parsed_description)
            else:
                st.markdown(description)
        else:
            st.info("No description available")

        st.divider()

        # Acceptance Criteria
        st.subheader("Acceptance Criteria")

        # Get rendered and raw fields
        rendered_fields = issue.get("renderedFields", {})
        acceptance_criteria_rendered = None
        acceptance_criteria = None
        ac_field_name = None

        # Known AC field IDs from different Jira instances
        known_ac_fields = [
            'customfield_10091', # Common AC field
            'customfield_10092',
            'customfield_10093',
            'customfield_10050',
            'Acceptance Criteria',
            'acceptance_criteria'
        ]

        # Method 1: Check known AC field IDs first
        for field_id in known_ac_fields:
            if field_id in fields:
                value = fields[field_id]
                if value:
                    if isinstance(value, dict) and value.get('type') == 'doc':
                        parsed = parse_adf_to_text(value)
                        if parsed and len(parsed.strip()) > 5:
                            acceptance_criteria = value
                            ac_field_name = field_id
                            if field_id in rendered_fields:
                                acceptance_criteria_rendered = rendered_fields[field_id]
                            break
                    elif isinstance(value, str) and len(value.strip()) > 5:
                        acceptance_criteria = value
                        ac_field_name = field_id
                        break

        # Method 2: Search for any custom field with ADF content (fallback)
        if not acceptance_criteria:
            skip_fields = ["attachment", "customfield_10223", "description", "customfield_10014"]
            potential_ac_fields = []

            for key in fields.keys():
                # Skip known non-AC fields
                if key.lower() in [f.lower() for f in skip_fields]:
                    continue

                field_value = fields[key]

                # Look for ADF format fields (type: "doc")
                if isinstance(field_value, dict) and field_value.get('type') == 'doc':
                    try:
                        parsed = parse_adf_to_text(field_value)
                        if parsed and len(parsed.strip()) > 20:
                            content = field_value.get('content', [])
                            has_list = any(node.get('type') in ['bulletList', 'taskList', 'orderedList']
                                         for node in content)

                            priority = 10 if has_list else 5

                            potential_ac_fields.append({
                                'field_name': key,
                                'content': field_value,
                                'parsed': parsed,
                                'length': len(parsed),
                                'priority': priority
                            })
                    except:
                        continue

            # Use the best match
            if potential_ac_fields:
                potential_ac_fields.sort(key=lambda x: (x['priority'], x['length']), reverse=True)
                best_match = potential_ac_fields[0]

                ac_field_name = best_match['field_name']
                acceptance_criteria = best_match['content']
                if ac_field_name in rendered_fields:
                    acceptance_criteria_rendered = rendered_fields[ac_field_name]

        # Debug: Show what field was found (only in debug mode)
        # Uncomment this section if you need to debug field detection
        # if ac_field_name:
        # with st.expander("Debug: Field Information", expanded=False):
        # st.write(f"**Field Name:** `{ac_field_name}`")
        # st.write(f"**Has Rendered Version:** {acceptance_criteria_rendered is not None}")
        # st.write(f"**Has Raw Version:** {acceptance_criteria is not None}")
        # Display acceptance criteria
        has_criteria = False

        # FIRST: Check if we have rendered HTML/text version (this is the best)
        if acceptance_criteria_rendered and isinstance(acceptance_criteria_rendered, str):
            # Strip HTML tags to check if there's actual content
            import re
            clean_text = re.sub('<[^<]+?>', '', acceptance_criteria_rendered)
            if clean_text.strip():
                has_criteria = True
                st.markdown(acceptance_criteria_rendered, unsafe_allow_html=True)
            else:
                # Rendered version is empty HTML
                acceptance_criteria_rendered = None

        # If no rendered version or it was empty, parse raw data
        if not has_criteria and acceptance_criteria:
            has_criteria = True
            # Handle raw field formats
            if isinstance(acceptance_criteria, dict):
                # Check if it's empty dict
                if not acceptance_criteria:
                    st.info("Acceptance criteria field is empty")
                else:
                    # Check if it's ADF format (has 'type' and 'version' keys)
                    if 'type' in acceptance_criteria and acceptance_criteria.get('type') == 'doc':
                        # Parse ADF format
                        try:
                            parsed_ac = parse_adf_to_text(acceptance_criteria)
                            if parsed_ac and parsed_ac.strip():
                                st.markdown(parsed_ac)
                            else:
                                # Parser returned empty
                                st.warning("ADF parser returned empty content")
                                with st.expander("Debug: View raw ADF structure"):
                                    st.json(acceptance_criteria)
                        except Exception as e:
                            st.error(f"Error parsing ADF: {str(e)}")
                            with st.expander("Debug: View raw ADF structure"):
                                st.json(acceptance_criteria)
                    else:
                        # Not ADF, might be a simple dict with value
                        if 'value' in acceptance_criteria:
                            st.markdown(acceptance_criteria['value'])
                        else:
                            # Unknown dict format
                            with st.expander("Unknown format. Click to see raw data"):
                                st.json(acceptance_criteria)
            elif isinstance(acceptance_criteria, list):
                # Check if list is empty
                if not acceptance_criteria:
                    st.info("Acceptance criteria field is empty")
                else:
                    # Handle list format - common for custom fields with options
                    criteria_items = []
                    for item in acceptance_criteria:
                        if isinstance(item, dict):
                            # Check for 'value' field (common in Jira custom fields)
                            if 'value' in item:
                                criteria_items.append(item['value'])
                            # Check for 'name' field
                            elif 'name' in item:
                                criteria_items.append(item['name'])
                            # Try to parse as ADF
                            else:
                                parsed_item = parse_adf_to_text(item)
                                if parsed_item and parsed_item.strip():
                                    criteria_items.append(parsed_item)
                        elif isinstance(item, str):
                            criteria_items.append(item)

                    # Display the extracted criteria
                    if criteria_items:
                        # Display as bullet points like in Jira
                        for criterion in criteria_items:
                            st.markdown(f"• {criterion}")
                    else:
                        st.info("No acceptance criteria content found")
            elif isinstance(acceptance_criteria, str):
                # Handle string format
                if acceptance_criteria.strip():
                    st.markdown(acceptance_criteria)
                else:
                    st.info("Acceptance criteria field is empty")
            else:
                # Unknown format - display as-is
                st.write(acceptance_criteria)

        if not has_criteria:
            st.info("No acceptance criteria found in this story.")

        st.divider()

        # Additional metadata
        with st.expander("Additional Information"):
            col1, col2 = st.columns(2)

            with col1:
                labels = fields.get("labels", [])
                if labels:
                    st.write("**Labels:**")
                    st.write(", ".join([f"`{label}`" for label in labels]))
                else:
                    st.write("**Labels:** None")

            with col2:
                components = fields.get("components", [])
                if components:
                    st.write("**Components:**")
                    st.write(", ".join([f"`{comp.get('name', '')}`" for comp in components]))
                else:
                    st.write("**Components:** None")


def display_xray_test_cases_section():
    """Display Xray test case extraction section"""
    st.header("Fetch Test Cases from Xray")

    st.info("Enter a Story ID (e.g., EAG-3306) - the app will automatically find linked Test Executions and fetch all test cases with steps.")

    # Display configuration
    col1, col2 = st.columns([1, 1])

    with col1:
        st.write(f"**JIRA URL:** {Config.JIRA_BASE_URL}")
        is_valid, error_msg = Config.validate_xray_config()
        if is_valid:
            st.write("**Xray API:** Configured")
        else:
            st.warning(f"Xray API: {error_msg}")

    with col2:
        try:
            from chroma_storage import ChromaTestCaseStorage
            chroma_storage = ChromaTestCaseStorage()
            stats = chroma_storage.get_statistics()
            st.metric("Test Cases in ChromaDB", stats['total_test_cases'])
            st.markdown('<a href="/ChromaDB_Viewer" target="_blank">View ChromaDB Viewer</a>', unsafe_allow_html=True)
        except:
            st.metric("Test Cases in ChromaDB", "N/A")
            st.markdown('<a href="/ChromaDB_Viewer" target="_blank">View ChromaDB Viewer</a>', unsafe_allow_html=True)

    st.markdown("---")

    # Input section
    col1, col2 = st.columns([3, 1])

    with col1:
        story_id = st.text_input(
            "Story ID",
            value="",
            placeholder="e.g., EAG-3306",
            help="Enter a JIRA Story ID - will automatically find linked Test Executions"
        )

    with col2:
        st.write("")
        fetch_tests = st.button("Fetch Test Cases", type="primary", width='stretch')

    if fetch_tests and story_id:
        with st.spinner(f"Fetching story {story_id} and linked test executions..."):
            try:
                # Step 1: Fetch story from JIRA
                jira_service = st.session_state.jira_service
                story = jira_service.get_issue(story_id)

                if not story:
                    st.error(f"Story {story_id} not found")
                else:
                    fields = story.get('fields', {})

                    # Display story info
                    st.success(f"Story {story_id} found: {fields.get('summary', 'N/A')}")

                    # Step 2: Look for Sub-Test Executions in subtasks
                    start_time = time.time()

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

                    elapsed_time = time.time() - start_time

                    # Combine story fetching and sub test execution timing
                    total_time = jira_service._story_fetch_time + elapsed_time
                    print(f"Story Fetching and Sub Test Execution: {Colors.CYAN}{total_time:.2f}s{Colors.RESET}\n")
                    print("=================================\n")

                    if not test_executions:
                        st.warning(f"No Test Executions found linked to story {story_id}")
                        st.info("Make sure the story has Sub-Test Execution subtasks linked to it.")
                    else:
                        # Display found test executions
                        st.info(f"Found {len(test_executions)} Test Execution(s):")
                        for te in test_executions:
                            st.write(f" - {te['key']} - {te['summary']}")

                        # Step 3: Fetch test cases from the first test execution
                        test_execution_id = test_executions[0]['key']

                        st.markdown("---")
                        with st.spinner(f"Fetching test cases from {test_execution_id}..."):
                            from xray_client import XrayCloudClient

                            xray_client = XrayCloudClient()

                            # Get test keys from test execution
                            test_keys = xray_client.get_tests_from_test_execution(test_execution_id)

                            if test_keys:
                                # Fetch full details with steps for each test
                                test_cases = []
                                progress_bar = st.progress(0)
                                status_text = st.empty()

                                # Start timing for total test case fetching
                                total_fetch_start = time.time()

                                for idx, test_key in enumerate(test_keys):
                                    status_text.text(f"Fetching test {idx + 1} of {len(test_keys)}: {test_key}")
                                    progress_bar.progress((idx + 1) / len(test_keys))

                                    test_details = xray_client.get_test_details_with_steps(test_key)
                                    test_cases.append(test_details)

                                # Calculate and log total test case fetching time
                                total_fetch_time = time.time() - total_fetch_start
                                print(f"\nTotal Test Case Fetching: {Colors.YELLOW}{total_fetch_time:.2f}s{Colors.RESET}\n")

                                progress_bar.empty()
                                status_text.empty()

                                st.success(f" Successfully fetched {len(test_cases)} test cases from Test Execution {test_execution_id}")

                                # Store in session state (including story details)
                                st.session_state.xray_test_cases = test_cases
                                st.session_state.xray_test_exec_id = test_execution_id
                                st.session_state.xray_story_id = story_id
                                st.session_state.xray_story_summary = fields.get('summary', '')

                                # Extract description (can be ADF or plain text)
                                description = fields.get('description', '')
                                if isinstance(description, dict):
                                    # ADF format - parse it
                                    description = parse_adf_to_text(description)

                                # Extract acceptance criteria using improved logic
                                acceptance_criteria = ''

                                # Known AC field IDs
                                known_ac_fields = [
                                    'customfield_10091', 'customfield_10092', 'customfield_10093',
                                    'customfield_10050', 'Acceptance Criteria', 'acceptance_criteria'
                                ]

                                # Method 1: Check known AC fields
                                for field_id in known_ac_fields:
                                    if field_id in fields:
                                        value = fields[field_id]
                                        if value:
                                            if isinstance(value, dict) and value.get('type') == 'doc':
                                                parsed = parse_adf_to_text(value)
                                                if parsed and len(parsed.strip()) > 5:
                                                    acceptance_criteria = parsed
                                                    break
                                            elif isinstance(value, str) and len(value.strip()) > 5:
                                                acceptance_criteria = value
                                                break

                                # Method 2: Fallback to auto-detection
                                if not acceptance_criteria:
                                    skip_fields = ["attachment", "customfield_10223", "description", "customfield_10014"]
                                    potential_ac_fields = []

                                    for key in fields.keys():
                                        if key.lower() in [f.lower() for f in skip_fields]:
                                            continue

                                        field_value = fields[key]

                                        if isinstance(field_value, dict) and field_value.get('type') == 'doc':
                                            try:
                                                parsed = parse_adf_to_text(field_value)
                                                if parsed and len(parsed.strip()) > 20:
                                                    content = field_value.get('content', [])
                                                    has_list = any(node.get('type') in ['bulletList', 'taskList', 'orderedList']
                                                                 for node in content)
                                                    priority = 10 if has_list else 5
                                                    potential_ac_fields.append({
                                                        'field_name': key,
                                                        'parsed': parsed,
                                                        'length': len(parsed),
                                                        'priority': priority
                                                    })
                                            except:
                                                continue

                                    if potential_ac_fields:
                                        potential_ac_fields.sort(key=lambda x: (x['priority'], x['length']), reverse=True)
                                        acceptance_criteria = potential_ac_fields[0]['parsed']

                                st.session_state.xray_story_description = description
                                st.session_state.xray_story_acceptance_criteria = acceptance_criteria
                            else:
                                st.warning(f"No test cases found in Test Execution {test_execution_id}")

            except Exception as e:
                st.error(f" Error: {str(e)}")
                import traceback
                with st.expander("Error Details"):
                    st.code(traceback.format_exc())

    # Display results and options (outside the fetch block to persist)
    if st.session_state.get('xray_test_cases'):
        test_cases = st.session_state.xray_test_cases
        test_exec_id = st.session_state.xray_test_exec_id
        story_id = st.session_state.get('xray_story_id', '')
        story_summary = st.session_state.get('xray_story_summary', '')

        # Display story information if available
        if story_id:
            st.markdown("---")
            st.subheader(f" Story: {story_id}")
            st.write(f"**{story_summary}**")

        # Summary metrics
        st.markdown("---")
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Test Execution", test_exec_id)

        with col2:
            st.metric("Total Test Cases", len(test_cases))

        with col3:
            total_steps = sum(tc.get('step_count', 0) for tc in test_cases)
            st.metric("Total Steps", total_steps)

        with col4:
            st.markdown("&nbsp;", unsafe_allow_html=True) # Spacing
            # Create a button-styled link that opens in new tab
            st.markdown(
                """
                <a href="/ChromaDB_Viewer" target="_blank" style="
                    display: inline-block;
                    width: 100%;
                    padding: 0.5rem 1rem;
                    background-color: #f0f2f6;
                    color: #31333F;
                    text-align: center;
                    text-decoration: none;
                    border-radius: 0.5rem;
                    border: 1px solid #e0e2e6;
                    font-weight: 400;
                    font-size: 1rem;
                    transition: all 0.3s;
                ">
                     View ChromaDB
                </a>
                """,
                unsafe_allow_html=True
            )

        # Display test cases table
        st.markdown("---")
        st.subheader("Test Cases Overview")

        df_list = []
        for idx, tc in enumerate(test_cases, start=1):
            df_list.append({
                'S.No': idx,
                'Test Key': tc.get('key'),
                'Title': tc.get('title'),
                'Type': tc.get('test_type', 'Manual'),
                'Steps': tc.get('step_count', 0)
            })

        df = pd.DataFrame(df_list)
        st.dataframe(df, width='stretch', height=400, hide_index=True)

        # Export and Storage options
        st.markdown("---")

        # Generate Excel file once and store in session state
        # Only generate if not already generated for this test execution
        if 'xray_excel_data' not in st.session_state or st.session_state.get('xray_excel_exec_id')!= test_exec_id:
            if not st.session_state.get('xray_excel_generating', False):
                st.session_state.xray_excel_generating = True
                try:
                    from xray_client import XrayCloudClient
                    xray_client = XrayCloudClient()
                    excel_file = xray_client.export_to_excel(test_cases, story_id=story_id)

                    with open(excel_file, 'rb') as f:
                        st.session_state.xray_excel_data = f.read()
                        st.session_state.xray_excel_exec_id = test_exec_id
                except Exception as e:
                    st.error(f" Error preparing Excel: {str(e)}")
                finally:
                    st.session_state.xray_excel_generating = False

        col1, col2 = st.columns(2)

        with col1:
            # Show download button
            if st.session_state.get('xray_excel_data'):
                from datetime import datetime
                st.download_button(
                    label=" Download Excel",
                    data=st.session_state.xray_excel_data,
                    file_name=f"xray_test_cases_{test_exec_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="primary",
                    width='stretch',
                    key="xray_excel_download_btn"
                )

        with col2:
            if st.button(" Store in ChromaDB", type="secondary", width='stretch', key="xray_store_chromadb_btn"):
                # Set flag to show modal
                st.session_state.show_storage_modal = True
                st.rerun()

        # Show storage modal if flag is set
        if st.session_state.get('show_storage_modal', False):
            @st.dialog(" Storing in ChromaDB", width="large")
            def storage_modal():
                # Add custom CSS for centered content, styling, and hide close button
                st.markdown("""
                <style>
                    /* Center the dialog content */
                    div[data-testid="stDialog"] > div {
                        max-width: 600px;
                        margin: 0 auto;
                    }
                    /* Disable background interactions */
                    div[data-testid="stDialog"] {
                        backdrop-filter: blur(3px);
                    }
                    /* Hide the X close button */
                    button[aria-label="Close"] {
                        display: none!important;
                    }
                </style>
                """, unsafe_allow_html=True)

                # Centered header with icon
                st.markdown("""
                    <div style="text-align: center; padding: 20px 0;">
                        <h2> Storing Data in ChromaDB</h2>
                        <p style="color: #666;">Please wait while we save your data...</p>
                        <p style="color: #ff6b6b; font-weight: bold;"> Do not close or navigate away</p>
                    </div>
                """, unsafe_allow_html=True)

                st.markdown("---")

                try:
                    from chroma_storage import ChromaTestCaseStorage
                    chroma_storage = ChromaTestCaseStorage()

                    # Get story information from session state
                    story_id_from_session = st.session_state.get('xray_story_id', story_id)
                    story_title = st.session_state.get('xray_story_summary', 'No title')
                    story_description = st.session_state.get('xray_story_description', '')
                    story_acceptance_criteria = st.session_state.get('xray_story_acceptance_criteria', '')
                    test_exec_id = st.session_state.get('xray_test_exec_id', '')

                    # Combine description and acceptance criteria
                    full_description = f"Description:\n{story_description}\n\nAcceptance Criteria:\n{story_acceptance_criteria}"

                    # Clean console output
                    print(f"\nStory Key: {story_id_from_session}")
                    print(f"Story Title: {story_title}")
                    print(f"Sub Execution: {test_exec_id}")
                    print(f"Test Case Count: {len(test_cases)}\n")

                    # Create centered progress indicators with styling
                    st.markdown("""
                        <div style="text-align: center; padding: 10px 0;">
                            <p style="font-size: 16px; color: #555;">Processing your data...</p>
                        </div>
                    """, unsafe_allow_html=True)

                    # Progress bar
                    progress_bar = st.progress(0)

                    # Status text (centered)
                    status_container = st.container()
                    with status_container:
                        status_text = st.empty()

                    # Define progress callbacks
                    def update_progress(progress: float):
                        progress_bar.progress(progress)

                    def update_status(status: str):
                        # Centered status text with icon
                        status_text.markdown(f"""
                            <div style="text-align: center; padding: 10px 0;">
                                <p style="font-size: 18px; font-weight: bold; color: #1f77b4;">
                                    {status}
                                </p>
                            </div>
                        """, unsafe_allow_html=True)

                    # Store in 3 collections with progress tracking
                    result = chroma_storage.store_complete_story_with_tests(
                        story_key=story_id_from_session,
                        story_summary=story_title,
                        story_description=full_description,
                        test_cases_list=test_cases,
                        update_existing=True,
                        progress_callback=update_progress,
                        status_callback=update_status
                    )

                    # Clear progress indicators
                    progress_bar.empty()
                    status_text.empty()

                    # Show success message briefly
                    st.markdown("""
                        <div style="text-align: center; padding: 20px 0;">
                            <h3 style="color: #28a745;"> Storage Completed Successfully!</h3>
                        </div>
                    """, unsafe_allow_html=True)

                    # Store result in session state
                    st.session_state.storage_result = result
                    st.session_state.test_cases_count = len(test_cases)
                    st.session_state.total_steps_count = sum(len(tc.get('steps', [])) for tc in test_cases)

                    # Auto-close modal after success
                    import time
                    time.sleep(0.5) # Brief pause to show success message
                    st.session_state.show_storage_modal = False
                    st.rerun()

                except Exception as e:
                    st.error(f" Error: {str(e)}")
                    import traceback
                    with st.expander("Error Details"):
                        st.code(traceback.format_exc())

                    # Auto-close after showing error for 3 seconds
                    import time
                    time.sleep(3)
                    st.session_state.show_storage_modal = False
                    st.rerun()

            # Show the modal
            storage_modal()

        # Show results after modal is closed
        if st.session_state.get('storage_result') and not st.session_state.get('show_storage_modal', False):
            result = st.session_state.storage_result
            test_cases_count = st.session_state.get('test_cases_count', 0)
            # Create detailed result message with breakdown
            story_skipped = 1 - result['story_added'] - result['story_updated']
            tc_skipped = test_cases_count - result['test_cases_added'] - result['test_cases_updated']

            # Build detailed message
            message = " **ChromaDB Storage Results:**\n\n"
            message += f"**Stories:** {result['story_added']} added, {result['story_updated']} updated, {story_skipped} skipped\n\n"
            message += f"**Test Cases:** {result['test_cases_added']} added, {result['test_cases_updated']} updated, {tc_skipped} skipped\n\n"
            message += f"**Test Steps:** {result.get('total_steps', 0)} total (stored as JSON in test cases)"

            st.session_state.xray_chroma_check_result = message

            # Show balloons only if something was added
            total_added = result['story_added'] + result['test_cases_added']
            if total_added > 0:
                st.balloons()

    # Display persistent check result message OUTSIDE columns (below buttons, above table)
    if st.session_state.get('xray_chroma_check_result'):
        st.markdown(st.session_state.xray_chroma_check_result)


def display_story_import_section():
    """Display Story/Epic Import section"""
    st.header("Import to ChromaDB")

    st.info("Enter a Story ID or Epic ID to import from Jira/Xray to ChromaDB")

    # Import type selector
    import_type = st.radio(
        "Import Type",
        options=["Story", "Bulk Epic"],
        horizontal=True,
        help="Choose to import one or more stories (comma-separated), or all stories in an epic"
    )

    col1, col2 = st.columns([3, 1])

    with col1:
        if import_type == "Story":
            issue_id = st.text_input(
                "Story ID(s)",
                placeholder="e.g., AGRDIG-3059, AGRDIG-3060",
                help="Enter one or more Jira Story IDs to import, separated by commas",
                key="import_story_id"
            )
        else:
            issue_id = st.text_input(
                "Epic ID",
                placeholder="e.g., AGRDIG-1000",
                help="Enter the Jira Epic ID to import all stories",
                key="import_epic_id"
            )

    with col2:
        st.write("")
        st.write("")
        if import_type == "Story":
            import_btn = st.button("Import Story", type="primary", use_container_width=True)
        else:
            import_btn = st.button("Import Epic", type="primary", use_container_width=True)

    col_proj, col_feat = st.columns(2)
    with col_proj:
        project_name_value = st.text_input(
            "Project Name",
            placeholder="e.g., AGRDIG",
            help="The project this data belongs to. Required so the data can be "
                 "retrieved and scoped by project later (including in the AI Test Generator).",
            key="import_project_name"
        ).strip()
    with col_feat:
        feature_name_value = st.text_input(
            "Feature Name",
            placeholder="e.g., Checkout Flow",
            help="Tag the imported story/epic data under this feature name so it can be "
                 "looked up later in the Projects & Features tab or AI Test Generator.",
            key="import_feature_name"
        )

    if import_btn and not project_name_value:
        st.error("Project Name is required.")
    elif import_btn and issue_id:
        if import_type == "Story":
            # Story Import (supports one or more comma-separated Story IDs)
            story_ids = []
            seen = set()
            for raw_id in issue_id.split(','):
                clean_id = raw_id.strip().upper()
                if clean_id and clean_id not in seen:
                    seen.add(clean_id)
                    story_ids.append(clean_id)

            if not story_ids:
                st.error("Please enter at least one valid Story ID.")
            else:
                try:
                    from story_import_workflow import StoryImportWorkflow

                    workflow = StoryImportWorkflow()
                    results = []

                    with st.spinner(f"Importing {len(story_ids)} story(ies)..."):
                        for sid in story_ids:
                            try:
                                result = workflow.import_story_with_tests(
                                    sid, feature_name=feature_name_value or None,
                                    project_key=project_name_value
                                )
                            except Exception as story_exc:
                                result = {
                                    'success': False,
                                    'story_key': sid,
                                    'story_stored': False,
                                    'test_cases_stored': 0,
                                    'test_executions_found': 0,
                                    'errors': [str(story_exc)]
                                }
                            results.append(result)

                    if feature_name_value:
                        st.caption(f" Tagged under feature: **{feature_name_value}**")

                    succeeded = [r for r in results if r.get('success')]
                    failed = [r for r in results if not r.get('success')]

                    if succeeded:
                        st.success(f"Successfully imported {len(succeeded)} of {len(results)} story(ies)!")
                    if failed:
                        st.error(f"Failed to import {len(failed)} of {len(results)} story(ies)")

                    # Aggregate summary
                    total_test_cases = sum(r.get('test_cases_stored', 0) for r in results)
                    total_executions = sum(r.get('test_executions_found', 0) for r in results)

                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Stories Imported", len(succeeded))
                    with col2:
                        st.metric("Test Cases Stored", total_test_cases)
                    with col3:
                        st.metric("Test Executions Found", total_executions)

                    # Per-story details
                    st.markdown("---")
                    st.subheader("Import Details")

                    for result in results:
                        status_icon = "" if result.get('success') else "FAILED: "
                        with st.expander(f"{status_icon}{result.get('story_key', 'Unknown')}", expanded=not result.get('success')):
                            st.markdown(f"**Story Key:** {result.get('story_key', 'Unknown')}")
                            st.markdown(f"**Test Cases Found:** {result.get('test_cases_stored', 0)}")
                            st.markdown(f"**Test Executions Found:** {result.get('test_executions_found', 0)}")

                            if result.get('success'):
                                if result.get('test_cases_stored', 0) > 0:
                                    st.success("Story has test cases (marked as 'Yes')")
                                else:
                                    st.warning("Story has no test cases (marked as 'No')")
                            else:
                                st.error(f"Failed to import story {result.get('story_key', 'Unknown')}")

                            if result.get('errors'):
                                for error in result['errors']:
                                    st.warning(error)

                    # Link to ChromaDB Viewer
                    st.markdown("---")
                    st.info("View imported data in [ChromaDB Viewer](/ChromaDB_Viewer)")

                except Exception as e:
                    st.error(f"Error: {str(e)}")
                    import traceback
                    with st.expander("Error Details"):
                        st.code(traceback.format_exc())

        else:
            # Bulk Epic Import
            try:
                from epic_bulk_import import EpicBulkImportWorkflow

                workflow = EpicBulkImportWorkflow()

                # Progress tracking
                progress_bar = st.progress(0)
                status_text = st.empty()

                def update_progress(current, total, message):
                    progress = current / total if total > 0 else 0
                    progress_bar.progress(progress)
                    status_text.text(f"{message} ({current}/{total})")

                def update_status(message):
                    status_text.text(message)

                with st.spinner(f"Importing epic {issue_id}..."):
                    result = workflow.import_epic(
                        epic_key=issue_id,
                        progress_callback=update_progress,
                        status_callback=update_status,
                        feature_name=feature_name_value or None,
                        project_key=project_name_value
                    )

                progress_bar.empty()
                status_text.empty()

                if result['success']:
                    if feature_name_value:
                        st.caption(f" Tagged under feature: **{feature_name_value}**")
                    st.success(f"Successfully imported epic {issue_id}!")

                    # Display summary
                    col1, col2, col3 = st.columns(3)

                    with col1:
                        st.metric("Stories Imported", result['stories_imported'])

                    with col2:
                        st.metric("Test Cases Imported", result['test_cases_imported'])

                    with col3:
                        duration = result.get('duration_seconds', 0)
                        st.metric("Duration", f"{duration}s")

                    # Show details
                    st.markdown("---")
                    st.subheader("Import Details")

                    st.markdown(f"**Epic Key:** {result['epic_key']}")
                    st.markdown(f"**Stories:** {result['stories_imported']}")
                    st.markdown(f"**Test Cases:** {result['test_cases_imported']}")
                    st.markdown(f"**Import ID:** {result['import_id']}")

                    # Show errors if any
                    if result['errors']:
                        with st.expander("Warnings and Errors", expanded=False):
                            for error in result['errors']:
                                st.warning(error)

                    # Link to ChromaDB Viewer
                    st.markdown("---")
                    st.info("View imported data in [ChromaDB Viewer](/ChromaDB_Viewer)")

                else:
                    st.error(f"Failed to import epic {issue_id}")
                    for error in result['errors']:
                        st.error(f" - {error}")

            except Exception as e:
                st.error(f"Error: {str(e)}")
                import traceback
                with st.expander("Error Details"):
                    st.code(traceback.format_exc())


def display_label_search_section(jira_service: JiraService):
    """Display label search section"""
    st.header("Search by Label")

    st.info("Tip: Enter a label name to find all stories with that label (e.g., 'Luxe')")

    col1, col2 = st.columns([2, 1])

    with col1:
        label_name = st.text_input(
            "Label Name",
            placeholder="e.g., Luxe",
            help="Enter the label name to search for stories"
        )

    with col2:
        st.write("") # Spacing
        col2a, col2b = st.columns(2)
        with col2a:
            search_label = st.button("Search by Label", type="primary", width='stretch')
        with col2b:
            if st.button("Clear Search", width='stretch'):
                # Clear all search-related session state
                for key in list(st.session_state.keys()):
                    if 'label_search' in key or 'label_' in key:
                        del st.session_state[key]
                st.rerun()

    # Advanced options
    with st.expander("Advanced Options", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            all_issue_types = ["Story", "Bug", "Task", "Epic", "Sub-task", "Sub-bug", "Test Execution", "Test", "Subtask"]
            issue_type_filter = st.multiselect(
                "Issue Type (for JQL search)",
                options=all_issue_types,
                default=all_issue_types, # Default to ALL types
                help="Select which issue types to include in the search. Default is ALL types."
            )
        with col2:
            # Force default to 500
            if 'max_results_label_search' not in st.session_state:
                st.session_state.max_results_label_search = 500

            max_results = st.slider(
                "Max Results",
                min_value=10,
                max_value=1000,
                value=st.session_state.max_results_label_search,
                step=50,
                key="max_results_slider",
                help="Maximum number of results to retrieve (higher values may take longer)"
            )

            # Update session state
            st.session_state.max_results_label_search = max_results

    # Initialize session state for label search results
    if 'label_search_results' not in st.session_state:
        st.session_state.label_search_results = None

    if search_label and label_name:
        with st.spinner(f"Searching for stories with label '{label_name}'..."):
            try:
                # Clean the label name
                label_query = label_name.strip()

                # Try direct API call to debug
                import requests
                from requests.auth import HTTPBasicAuth

                # Build JQL query
                jql_parts = [f'labels = "{label_query}"']
                if issue_type_filter:
                    types_str = ', '.join([f'"{t}"' for t in issue_type_filter])
                    jql_parts.append(f'issuetype IN ({types_str})')
                jql = " AND ".join(jql_parts) + " ORDER BY created DESC"



                # Use POST method with /rest/api/3/search/jql endpoint
                url = f"{jira_service.base_url}/rest/api/3/search/jql"
                headers = {
                    "Accept": "application/json",
                    "Content-Type": "application/json"
                }
                auth = HTTPBasicAuth(jira_service.email, jira_service.api_token)

                # Fetch ALL results using pagination with nextPageToken
                all_issues = []
                batch_size = 100 # Jira Cloud hard limit
                next_page_token = None

                while True:
                    # Build request body for POST
                    payload = {
                        "jql": jql,
                        "maxResults": batch_size,
                        "fields": ["summary", "status", "assignee", "priority", "issuetype", "labels", "created"]
                    }

                    # Add nextPageToken for subsequent requests
                    if next_page_token:
                        payload["nextPageToken"] = next_page_token

                    response = requests.post(url, headers=headers, auth=auth, json=payload, timeout=30)
                    response.raise_for_status()
                    batch_results = response.json()

                    batch_issues = batch_results.get("issues", [])

                    if not batch_issues or len(batch_issues) == 0:
                        # No more results
                        break

                    all_issues.extend(batch_issues)

                    # Check if we've reached max_results limit
                    if len(all_issues) >= max_results:
                        break

                    # Get next page token
                    next_page_token = batch_results.get("nextPageToken")

                    # If no next page token, we've got all results
                    if not next_page_token:
                        break

                issues = all_issues
                total = len(all_issues) # Since the new API doesn't return total, use actual count
                st.success(f"Retrieved {len(all_issues)} issues")

                # Store results in session state
                st.session_state.label_search_results = {
                    'issues': issues,
                    'total': total,
                    'label_name': label_name,
                    'max_results': max_results
                }

            except Exception as e:
                error_msg = str(e)
                if "400" in error_msg:
                    st.error(f"Invalid label name or JQL query. Please check the label name.")
                elif "401" in error_msg or "403" in error_msg:
                    st.error(f"Authentication failed. Please check your Jira credentials.")
                elif "404" in error_msg:
                    st.error(f"Endpoint not found. Your Jira instance may not support this API.")
                else:
                    st.error(f"Error searching by label: {error_msg}")

    # Display results from session state (persists across reruns)
    if st.session_state.label_search_results:
        issues = st.session_state.label_search_results['issues']
        total = st.session_state.label_search_results['total']
        label_name = st.session_state.label_search_results['label_name']

        if issues:
                    # Display results in a table
                    results_list = []
                    for issue in issues:
                        fields = issue.get("fields", {})
                        results_list.append({
                            "Key": issue.get("key", ""),
                            "Type": (fields.get("issuetype") or {}).get("name", ""),
                            "Summary": fields.get("summary", ""),
                            "Status": (fields.get("status") or {}).get("name", ""),
                            "Priority": (fields.get("priority") or {}).get("name", "N/A"),
                            "Assignee": (fields.get("assignee") or {}).get("displayName", "Unassigned"),
                            "Labels": ", ".join(fields.get("labels", []))
                        })

                    df = pd.DataFrame(results_list)

                    # Store data in session state to persist across reruns
                    st.session_state['label_search_df'] = df

                    # Add filters with unique keys
                    st.subheader("Filter Results")
                    col1, col2, col3 = st.columns(3)

                    with col1:
                        all_types = sorted(df["Type"].unique().tolist())
                        filter_type = st.multiselect(
                            "Filter by Type",
                            options=all_types,
                            key=f"label_type_filter_{label_name}",
                            placeholder="All Types"
                        )

                    with col2:
                        all_statuses = sorted(df["Status"].unique().tolist())
                        filter_status = st.multiselect(
                            "Filter by Status",
                            options=all_statuses,
                            key=f"label_status_filter_{label_name}",
                            placeholder="All Statuses"
                        )

                    with col3:
                        all_priorities = sorted(df["Priority"].unique().tolist())
                        filter_priority = st.multiselect(
                            "Filter by Priority",
                            options=all_priorities,
                            key=f"label_priority_filter_{label_name}",
                            placeholder="All Priorities"
                        )

                    # Show active filters as chips
                    active_filters = []
                    if len(filter_type) > 0:
                        active_filters.extend([f"Type: {t}" for t in filter_type])
                    if len(filter_status) > 0:
                        active_filters.extend([f"Status: {s}" for s in filter_status])
                    if len(filter_priority) > 0:
                        active_filters.extend([f"Priority: {p}" for p in filter_priority])

                    if active_filters:
                        st.write("**Active Filters:**")
                        # Display as a formatted string with badges
                        filter_text = " • ".join(active_filters)
                        st.info(f"{filter_text}")

                        # Add clear all filters button
                        if st.button("Clear All Filters", key="clear_filters_label"):
                            # Clear session state keys for filters
                            for key in [f"label_type_filter_{label_name}",
                                       f"label_status_filter_{label_name}",
                                       f"label_priority_filter_{label_name}"]:
                                if key in st.session_state:
                                    del st.session_state[key]
                            st.rerun()

                    # Apply filters - if list is empty, don't filter
                    filtered_df = df.copy()

                    if len(filter_type) > 0:
                        filtered_df = filtered_df[filtered_df["Type"].isin(filter_type)]

                    if len(filter_status) > 0:
                        filtered_df = filtered_df[filtered_df["Status"].isin(filter_status)]

                    if len(filter_priority) > 0:
                        filtered_df = filtered_df[filtered_df["Priority"].isin(filter_priority)]

                    # Display filtered table
                    st.dataframe(
                        filtered_df,
                        width='stretch',
                        hide_index=True,
                        column_config={
                            "Key": st.column_config.TextColumn("Issue Key", width="small"),
                            "Type": st.column_config.TextColumn("Type", width="small"),
                            "Summary": st.column_config.TextColumn("Summary", width="large"),
                            "Status": st.column_config.TextColumn("Status", width="small"),
                            "Priority": st.column_config.TextColumn("Priority", width="small"),
                            "Assignee": st.column_config.TextColumn("Assignee", width="medium"),
                            "Labels": st.column_config.TextColumn("Labels", width="medium"),
                        }
                    )

                    st.info(f"Showing {len(filtered_df)} of {len(df)} results")

                    # Export option
                    if st.button("Export to CSV"):
                        csv = filtered_df.to_csv(index=False)
                        st.download_button(
                            label="Download CSV",
                            data=csv,
                            file_name=f"jira_stories_label_{label_name}.csv",
                            mime="text/csv"
                        )
        else:
            st.warning(f"No issues found with label '{label_name}'")


def display_search_section(jira_service: JiraService):
    """Display advanced search section"""
    st.header("Advanced Search")

    with st.expander("JQL Search", expanded=False):
        st.write("Use JQL (Jira Query Language) to search for issues")

        # Common JQL templates
        jql_templates = {
            "All Stories in Current Sprint": "sprint in openSprints() AND type = Story",
            "My Open Issues": "assignee = currentUser() AND status!= Done",
            "Recently Updated": "updated >= -7d ORDER BY updated DESC",
            "High Priority Bugs": "type = Bug AND priority = High",
            "Custom Query": ""
        }

        template_choice = st.selectbox(
            "Select JQL Template",
            options=list(jql_templates.keys()),
            index=0
        )

        jql_query = st.text_area(
            "JQL Query",
            value=jql_templates[template_choice],
            height=100,
            help="Enter your JQL query. Learn more: https://www.atlassian.com/software/jira/guides/jql"
        )

        max_results = st.slider("Max Results", min_value=10, max_value=100, value=50, step=10)

        if st.button("Search", type="primary"):
            if jql_query:
                with st.spinner("Searching..."):
                    try:
                        search_results = jira_service.search_issues(
                            jql=jql_query,
                            max_results=max_results,
                            fields=["summary", "status", "assignee", "priority", "issuetype"]
                        )

                        issues = search_results.get("issues", [])
                        st.success(f"Found {len(issues)} issues")

                        if issues:
                            # Display results in a table
                            results_list = []
                            for issue in issues:
                                fields = issue.get("fields", {})
                                results_list.append({
                                    "Key": issue.get("key", ""),
                                    "Type": (fields.get("issuetype") or {}).get("name", ""),
                                    "Summary": fields.get("summary", ""),
                                    "Status": (fields.get("status") or {}).get("name", ""),
                                    "Priority": (fields.get("priority") or {}).get("name", "N/A"),
                                    "Assignee": (fields.get("assignee") or {}).get("displayName", "Unassigned")
                                })

                            df = pd.DataFrame(results_list)
                            st.dataframe(df, width='stretch', hide_index=True)

                    except Exception as e:
                        st.error(f"Search failed: {str(e)}")
            else:
                st.warning("Please enter a JQL query")


def main():
    """Main application function"""
    st.title("AI Test Case Generator")
    st.markdown("---")

    # Initialize session state
    initialize_session_state()

    # Setup Jira connection
    is_connected = setup_jira_connection()

    if not is_connected:
        st.error(
            "Could not connect to Jira. Please check the Jira URL, email, and API "
            "token configured in the environment/.env file."
        )
        return

    # Create tabs for different sections
    tab1, tab2 = st.tabs([
        "AI Test Generator",
        "Import Data"
    ])

    with tab1:
        display_ai_test_generator_section()

    with tab2:
        display_story_import_section()


def display_feature_management_section():
    """Display Project/Feature management section.

    Flow: enter a Project, create or select a Feature under it, then pull a Story
    from Jira (+ its Xray test cases) and tag/store it under that feature. Each
    feature has a table of all its stories and test cases.
    """
    from chroma_storage import ChromaTestCaseStorage
    import re as _re

    st.header(" Projects & Features")
    st.markdown("""
    Organize stories and test cases under **Features** within a **Project**.
    1. Enter a Project, then create or select a Feature.
    2. Pull a Story ID (and its test cases) from Jira and tag it under that Feature.
    3. View a table of all stories/test cases stored under the Feature.
    """)
    st.markdown("---")

    chroma = ChromaTestCaseStorage()

    # ---- Step 1: Project ----
    st.subheader("Step 1: Project")
    project_key = st.text_input(
        "Project Key",
        placeholder="e.g., AGRDIG",
        help="The Jira project key these features belong to",
        key="feat_project_key"
    ).strip().upper()

    if not project_key:
        st.info("Enter a Project Key to continue.")
        return

    existing_features = chroma.get_features_by_project(project_key)

    # ---- Step 2: Feature ----
    st.markdown("---")
    st.subheader("Step 2: Feature")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Select an Existing Feature**")
        feature_options = {"-- None --": None}
        for f in existing_features:
            feature_options[f"{f.get('feature_name')} ({f.get('feature_id')})"] = f.get('feature_id')

        selected_label = st.selectbox("Existing Features", list(feature_options.keys()), key="feat_select_existing")
        selected_feature_id = feature_options[selected_label]

    with col2:
        st.markdown("**Or Create a New Feature**")
        new_feature_name = st.text_input("Feature Name", placeholder="e.g., Checkout Flow", key="feat_new_name")
        new_feature_desc = st.text_area("Description (optional)", key="feat_new_desc", height=68)

        if st.button(" Create Feature", use_container_width=True, disabled=not new_feature_name.strip()):
            slug = _re.sub(r'[^a-z0-9]+', '-', new_feature_name.strip().lower()).strip('-')
            feature_id = f"{project_key}-{slug}"
            if chroma.store_feature(feature_id, project_key, new_feature_name.strip(), new_feature_desc.strip()):
                st.success(f" Feature '{new_feature_name}' created (id: {feature_id})")
                st.session_state.feat_select_existing = f"{new_feature_name.strip()} ({feature_id})"
                st.rerun()
            else:
                st.error("Failed to create feature.")

    active_feature_id = selected_feature_id
    if not active_feature_id:
        st.info("Select or create a Feature to tag stories under it.")
        return

    active_feature = chroma.get_feature(active_feature_id)
    if not active_feature:
        st.error("Could not load the selected feature.")
        return

    st.success(f"Active Feature: **{active_feature.get('feature_name')}** (Project: {project_key})")

    # ---- Step 3: Add a Story to this Feature ----
    st.markdown("---")
    st.subheader("Step 3: Pull a Story into this Feature")

    col1, col2 = st.columns([3, 1])
    with col1:
        feat_story_id = st.text_input(
            "Story ID",
            placeholder="e.g., AGRDIG-3500",
            key="feat_story_id_input"
        )
    with col2:
        st.write("")
        st.write("")
        fetch_and_tag = st.button("Fetch & Tag Story", type="primary", use_container_width=True)

    if fetch_and_tag and feat_story_id:
        try:
            jira_service = st.session_state.jira_service
            with st.spinner(f"Fetching {feat_story_id} from Jira..."):
                story_data = jira_service.get_issue(feat_story_id.strip().upper())

            if not story_data:
                st.error(f"Story {feat_story_id} not found in Jira")
            else:
                fields = story_data.get('fields', {})
                description = fields.get('description', '')
                if isinstance(description, dict):
                    description = parse_adf_to_text(description)

                story_key = feat_story_id.strip().upper()
                test_case_count = 0
                test_cases_to_store = []

                # Try to pull linked Xray test cases as well
                try:
                    from xray_client import XrayCloudClient
                    xray = XrayCloudClient()
                    xray.authenticate()
                    test_keys = xray.get_tests_for_story(story_key)
                    for test_key in test_keys:
                        try:
                            details = xray.get_test_details_with_steps(test_key)
                            test_cases_to_store.append(details)
                        except Exception:
                            pass
                    test_case_count = len(test_cases_to_store)
                except Exception as e:
                    st.caption(f"Could not fetch Xray test cases automatically: {e}")

                chroma.store_story(
                    story_key=story_key,
                    summary=fields.get('summary', ''),
                    description=description,
                    test_case_count=test_case_count,
                    update_existing=True,
                    project_key=project_key,
                    feature_id=active_feature_id,
                    feature_name=active_feature.get('feature_name')
                )

                for tc in test_cases_to_store:
                    chroma.store_test_case_with_steps(
                        test_key=tc['key'],
                        story_key=story_key,
                        summary=tc['title'],
                        steps=tc['steps'],
                        update_existing=True,
                        project_key=project_key,
                        feature_id=active_feature_id,
                        feature_name=active_feature.get('feature_name')
                    )

                chroma.update_feature_counts(active_feature_id)

                st.success(
                    f" Story {story_key} tagged under feature '{active_feature.get('feature_name')}' "
                    f"with {test_case_count} test case(s)."
                )
                st.rerun()

        except Exception as e:
            st.error(f"Error fetching/tagging story: {str(e)}")
            st.exception(e)

    # ---- Step 4: Feature Table ----
    st.markdown("---")
    st.subheader(f" Feature Details: {active_feature.get('feature_name')}")

    feature_stories = chroma.get_stories_by_feature(active_feature_id)
    feature_tests = chroma.get_test_cases_by_feature(active_feature_id)

    col1, col2 = st.columns(2)
    with col1:
        st.metric("Stories", len(feature_stories))
    with col2:
        st.metric("Test Cases", len(feature_tests))

    st.markdown("**Stories**")
    if feature_stories:
        stories_df = pd.DataFrame([{
            'Story ID': s.get('story_key', ''),
            'Title': s.get('title', ''),
            'Status': s.get('status', ''),
            'Has Test Cases': s.get('has_test_cases', 'No')
        } for s in feature_stories])
        st.dataframe(stories_df, use_container_width=True, hide_index=True)
    else:
        st.caption("No stories tagged under this feature yet.")

    st.markdown("**Test Cases**")
    if feature_tests:
        tests_df = pd.DataFrame([{
            'Test ID': t.get('test_key', ''),
            'Story ID': t.get('story_key', ''),
            'Summary': t.get('summary', t.get('title', '')),
            'Steps': len(t.get('steps', []))
        } for t in feature_tests])
        st.dataframe(tests_df, use_container_width=True, hide_index=True)
    else:
        st.caption("No test cases tagged under this feature yet.")


def display_ai_test_generator_section():
    """Display AI Test Case Generator section"""
    st.markdown(
        "##### AI Test Case Generator",
        help=(
            "How it works: enter a Story ID and fetch from Jira, review the story details, "
            "choose to generate based on similar stories or from scratch, then review and "
            "approve the generated test cases. Approved tests are stored in ChromaDB."
        )
    )

    # Progress indicator reflecting how far along the flow the user is
    _step_names = ["Fetch Story", "Review Story Details & Choose Method", "Review and Approve Tests"]
    if st.session_state.get('ai_generated_tests'):
        _current_step = 3
    elif st.session_state.get('ai_fetched_story'):
        _current_step = 2
    else:
        _current_step = 1
    st.progress(_current_step / len(_step_names))
    st.caption(f"Step {_current_step} of {len(_step_names)}: {_step_names[_current_step - 1]}")

    col1, col2, col3 = st.columns([3, 2, 2])

    with col1:
        story_id = st.text_input(
            "Story ID",
            placeholder="e.g., AGRDIG-3500",
            help="Enter the Jira story ID",
            key="ai_story_id_input",
            label_visibility="collapsed"
        )

    with col2:
        project_name_input = st.text_input(
            "Project Name",
            placeholder="Project Name",
            help="Enter the project this story belongs to. Required so test case "
                 "generation retrieves and reuses data scoped to this project only.",
            key="ai_project_name_input",
            label_visibility="collapsed"
        )

    with col3:
        feature_name_input = st.text_input(
            "Feature Name",
            placeholder="Feature Name",
            help="Enter the feature name this story belongs to, so related stories/test "
                 "cases can be grouped and reused.",
            key="ai_feature_name_input",
            label_visibility="collapsed"
        )

    fetch_button = st.button("Fetch Story", type="primary", use_container_width=True)

    # Fetch story when button clicked
    if fetch_button and story_id and not project_name_input.strip():
        st.error("Project Name is required.")
    elif fetch_button and story_id and not feature_name_input.strip():
        st.error("Feature Name is required.")
    if fetch_button and story_id and project_name_input.strip() and feature_name_input.strip():
        try:
            from jira_service import JiraService
            jira_service = st.session_state.jira_service

            with st.spinner(f"Fetching story {story_id}..."):
                story_data = jira_service.get_issue(story_id.strip().upper())

            if story_data:
                fields = story_data.get('fields', {})
                rendered_fields = story_data.get('renderedFields', {})

                # Extract story details
                story_info = {
                    'story_key': story_id.strip().upper(),
                    'title': fields.get('summary', ''),
                    'description': '',
                    'acceptance_criteria': '',
                    'status': fields.get('status', {}).get('name', ''),
                    'priority': fields.get('priority', {}).get('name', ''),
                    'assignee': fields.get('assignee', {}).get('displayName', 'Unassigned') if fields.get('assignee') else 'Unassigned',
                    'issue_type': fields.get('issuetype', {}).get('name', ''),
                    'labels': fields.get('labels', []),
                    'components': fields.get('components', [])
                }

                # Extract description
                description = fields.get('description', '')
                if isinstance(description, dict):
                    description = parse_adf_to_text(description)
                story_info['description'] = description

                # Extract acceptance criteria using improved logic
                # Known AC field IDs from different Jira instances
                known_ac_fields = [
                    'customfield_10091', # Common AC field
                    'customfield_10092',
                    'customfield_10093',
                    'customfield_10050',
                    'Acceptance Criteria',
                    'acceptance_criteria'
                ]

                acceptance_criteria_text = ''
                acceptance_criteria_html = None
                ac_field_name = None

                # Method 1: Check known AC field IDs first
                for field_id in known_ac_fields:
                    if field_id in fields:
                        value = fields[field_id]
                        if value:
                            if isinstance(value, dict) and value.get('type') == 'doc':
                                parsed = parse_adf_to_text(value)
                                if parsed and len(parsed.strip()) > 5:
                                    acceptance_criteria_text = parsed
                                    ac_field_name = field_id
                                    break
                            elif isinstance(value, str) and len(value.strip()) > 5:
                                acceptance_criteria_text = value
                                ac_field_name = field_id
                                break

                # Method 2: Search for any custom field with ADF content (fallback)
                if not acceptance_criteria_text:
                    skip_fields = ["attachment", "customfield_10223", "description", "customfield_10014"]
                    potential_ac_fields = []

                    for key in fields.keys():
                        if key.lower() in [f.lower() for f in skip_fields]:
                            continue

                        field_value = fields[key]

                        if isinstance(field_value, dict) and field_value.get('type') == 'doc':
                            try:
                                parsed = parse_adf_to_text(field_value)
                                if parsed and len(parsed.strip()) > 20:
                                    content = field_value.get('content', [])
                                    has_list = any(node.get('type') in ['bulletList', 'taskList', 'orderedList']
                                                 for node in content)

                                    priority = 10 if has_list else 5

                                    potential_ac_fields.append({
                                        'field_name': key,
                                        'parsed': parsed,
                                        'length': len(parsed),
                                        'priority': priority
                                    })
                            except:
                                continue

                    if potential_ac_fields:
                        potential_ac_fields.sort(key=lambda x: (x['priority'], x['length']), reverse=True)
                        acceptance_criteria_text = potential_ac_fields[0]['parsed']
                        ac_field_name = potential_ac_fields[0]['field_name']

                # Try to get rendered HTML version if available
                if ac_field_name:
                    if ac_field_name in rendered_fields:
                        import re
                        rendered_ac = rendered_fields[ac_field_name]
                        if isinstance(rendered_ac, str):
                            clean_text = re.sub('<[^<]+?>', '', rendered_ac)
                            if clean_text.strip():
                                acceptance_criteria_html = rendered_ac

                # Set the values
                story_info['acceptance_criteria'] = acceptance_criteria_text
                if acceptance_criteria_html:
                    story_info['acceptance_criteria_html'] = acceptance_criteria_html

                # Store in session state
                st.session_state.ai_fetched_story = story_info
                st.session_state.ai_project_name = project_name_input.strip().upper() if project_name_input else ''
                st.session_state.ai_feature_name = feature_name_input.strip() if feature_name_input else ''
                # Reset any previous feature-lookup / clarification state for a fresh story
                st.session_state.pop('ai_feature_lookup', None)
                st.session_state.pop('ai_feature_decision', None)
                st.session_state.pop('ai_feature_existing_stories', None)
                st.session_state.pop('ai_feature_existing_tests', None)
                st.session_state.pop('ai_clarify_method', None)
                st.session_state.pop('ai_clarify_params', None)
                st.session_state.pop('ai_clarify_qa_history', None)
                st.session_state.pop('ai_clarify_current_question', None)
                st.session_state.pop('ai_clarify_reasoning', None)
                st.session_state.pop('ai_clarify_answers', None)
                st.session_state.pop('ai_clarify_ready', None)
                st.success(f" Successfully fetched story: {story_info['title']}")
                st.rerun()

            else:
                st.error(f"Story {story_id} not found in Jira")

        except Exception as e:
            st.error(f"Error fetching story: {str(e)}")
            st.exception(e)

    story = st.session_state.get('ai_fetched_story')

    if story:
        col_left, col_right = st.columns([1, 1])

        with col_right:
            st.markdown("---")
            st.markdown("###### Review Story Details")

            # Display story information in a nice format
            col1, col2, col3 = st.columns(3)

            with col1:
                st.markdown(f"**Story ID:** {story['story_key']}")
                st.markdown(f"**Status:** {story['status']}")

            with col2:
                st.markdown(f"**Priority:** {story['priority']}")
                st.markdown(f"**Type:** {story['issue_type']}")

            with col3:
                st.markdown(f"**Assignee:** {story['assignee']}")

            st.markdown(f"**Title:** {story['title']}")

            with st.expander("Description", expanded=True):
                st.write(story['description'] if story['description'] else "No description available")

            with st.expander("Acceptance Criteria", expanded=True):
                # Use HTML version if available (displays exactly like Jira)
                if story.get('acceptance_criteria_html'):
                    st.markdown(story['acceptance_criteria_html'], unsafe_allow_html=True)
                elif story.get('acceptance_criteria'):
                    st.write(story['acceptance_criteria'])
                else:
                    st.write("No acceptance criteria available")

        with col_left:
            # Step 2.5: Feature-aware lookup
            # Checks for existing data by Feature Name only (not the specific story being
            # generated), since what matters here is whether the feature already has data.
            # If the user edits the Feature Name field after already fetching the story,
            # pick up the new value and re-check instead of using the stale one from fetch time.
            current_feature_name_input = (feature_name_input or '').strip()
            current_project_name_input = (project_name_input or '').strip().upper()
            if (current_feature_name_input != st.session_state.get('ai_feature_name', '')
                    or current_project_name_input != st.session_state.get('ai_project_name', '')):
                st.session_state.ai_feature_name = current_feature_name_input
                st.session_state.ai_project_name = current_project_name_input
                st.session_state.pop('ai_feature_decision', None)
                st.session_state.pop('ai_feature_existing_stories', None)
                st.session_state.pop('ai_feature_existing_tests', None)

            feature_name = st.session_state.get('ai_feature_name', '')
            project_name = st.session_state.get('ai_project_name', '')
            if 'ai_feature_decision' not in st.session_state:
                from chroma_storage import ChromaTestCaseStorage
                feature_chroma = ChromaTestCaseStorage()

                existing_feature_stories = []
                existing_feature_tests = []
                lookup_label = ""

                if feature_name:
                    existing_feature_stories = feature_chroma.get_stories_by_feature_name(
                        feature_name, project_key=project_name or None
                    )
                    existing_feature_tests = feature_chroma.get_test_cases_by_feature_name(
                        feature_name, project_key=project_name or None
                    )
                    lookup_label = f"feature **{feature_name}** in project **{project_name}**" if project_name else f"feature **{feature_name}**"

                has_existing = bool(existing_feature_stories or existing_feature_tests)

                st.markdown("---")
                st.markdown(
                    f"###### Existing Data Check: \"{feature_name}\"" if feature_name else "###### Existing Data Check"
                )

                if has_existing:
                    st.success(
                        f" We have existing data for {lookup_label} — "
                        f"**{len(existing_feature_stories)}** stories and **{len(existing_feature_tests)}** "
                        f"test cases stored. Are these okay to use for generating new test cases, "
                        f"or would you like to pull fresh details from Jira instead?"
                    )

                    with st.expander(" Preview existing stories/test cases found", expanded=False):
                        for s in existing_feature_stories[:10]:
                            st.markdown(f"- **{s.get('story_key', 'N/A')}**: {s.get('title', 'N/A')}")
                        if len(existing_feature_stories) > 10:
                            st.caption(f"... and {len(existing_feature_stories) - 10} more stories")
                        for tc in existing_feature_tests[:10]:
                            st.markdown(f" - {tc.get('test_key', 'N/A')}: {tc.get('summary', tc.get('title', 'N/A'))}")
                        if len(existing_feature_tests) > 10:
                            st.caption(f"... and {len(existing_feature_tests) - 10} more test cases")
                else:
                    if feature_name:
                        st.warning(
                            f" We don't have any existing data for feature \"{feature_name}\". "
                            f"Pull fresh data from Jira below to get started."
                        )
                    else:
                        st.warning(
                            " No feature name was entered, so there's no existing feature data to check. "
                            "Pull fresh data from Jira below to get started."
                        )

                    # Show the user what feature names actually exist, so they can pick a
                    # known one instead of guessing (e.g. typing "checkout" when it's really "PDP").
                    all_features = feature_chroma.get_all_features()
                    if all_features:
                        existing_names = sorted(
                            {f.get('feature_name', '') for f in all_features if f.get('feature_name')}
                        )
                        if existing_names:
                            st.caption(
                                " Existing feature names available: "
                                + ", ".join(f"`{name}`" for name in existing_names)
                            )

                # Always show both options, regardless of whether existing data was found,
                # so the user explicitly decides every time instead of auto-proceeding.
                col1, col2 = st.columns(2)
                with col1:
                    use_existing_clicked = st.button(
                        " Use Existing Feature Data", type="primary", use_container_width=True,
                        key="use_existing_feature_data", disabled=not has_existing
                    )
                with col2:
                    pull_fresh_clicked = st.button(
                        " Pull Fresh Data from Jira", use_container_width=True,
                        key="pull_fresh_feature_data"
                    )

                if use_existing_clicked:
                    st.session_state.ai_feature_decision = 'use_existing'
                    st.session_state.ai_feature_existing_stories = existing_feature_stories
                    st.session_state.ai_feature_existing_tests = existing_feature_tests
                    st.rerun()

                if pull_fresh_clicked:
                    st.session_state.ai_feature_decision = 'fetch_fresh'
                    st.session_state.ai_fresh_fetch_pending = True
                    st.rerun()

                st.stop()

            # If the user chose to pull fresh data, ask for a Feature ID or Story ID so we know
            # exactly what to re-fetch from Jira/Xray and merge into the feature's table.
            if st.session_state.get('ai_fresh_fetch_pending'):
                st.markdown("---")
                st.markdown("###### Pull Fresh Data from Jira")
                st.caption(
                    "Enter a Feature ID or a Story ID. We'll fetch the latest details from Jira/Xray "
                    "and add anything that's missing to that feature's table (existing data is kept)."
                )
                fresh_id_input = st.text_input(
                    "Feature ID or Story ID",
                    placeholder="e.g., AGRDIG-checkout-flow or AGRDIG-3059",
                    key="ai_fresh_fetch_id_input"
                )
                fetch_merge_clicked = st.button(" Fetch & Merge", key="ai_fresh_fetch_merge_btn")

                if fetch_merge_clicked and fresh_id_input.strip():
                    fresh_id = fresh_id_input.strip()
                    try:
                        from chroma_storage import ChromaTestCaseStorage
                        from story_import_workflow import StoryImportWorkflow

                        fresh_chroma = ChromaTestCaseStorage()
                        workflow = StoryImportWorkflow()

                        # Determine whether fresh_id is a Feature ID (existing feature) or a Story ID
                        feature_match = fresh_chroma.get_feature(fresh_id)

                        if feature_match:
                            # It's a Feature ID: merge the current story into that feature's table
                            resolved_feature_name = feature_match.get('feature_name', feature_name)
                            resolved_project_key = feature_match.get('project_key', project_name or None)
                            import_result = workflow.import_story_with_tests(
                                story['story_key'], feature_name=resolved_feature_name,
                                project_key=resolved_project_key
                            )
                        else:
                            # Treat it as a Story ID: fetch that story and merge into the current feature
                            import_result = workflow.import_story_with_tests(
                                fresh_id, feature_name=feature_name or None,
                                project_key=project_name or None
                            )

                        if import_result.get('success', True) and import_result.get('story_stored'):
                            st.success(
                                f" Fetched and merged {import_result['story_key']}: "
                                f"{import_result.get('test_cases_stored', 0)} test case(s) stored/updated."
                            )
                        for err in import_result.get('errors', []):
                            st.warning(err)

                        if not import_result.get('errors'):
                            st.session_state.pop('ai_fresh_fetch_pending', None)
                            st.rerun()
                    except Exception as e:
                        st.error(f"Error fetching/merging: {str(e)}")
                        st.exception(e)

                st.stop()

            st.markdown("---")
            st.markdown("###### Choose Generation Method")

            using_feature_table = (
                st.session_state.get('ai_feature_decision') == 'use_existing'
                and st.session_state.get('ai_feature_existing_stories')
            )

            num_tests_shared = st.number_input(
                "Test Cases to Generate",
                min_value=1,
                max_value=20,
                value=5,
                key="num_tests_shared"
            )
            num_tests_similar = num_tests_shared
            num_tests_scratch = num_tests_shared

            col1, col2 = st.columns(2)

            with col1:
                if using_feature_table:
                    feat_stories_count = len(st.session_state.get('ai_feature_existing_stories', []))
                    feat_tests_count = len(st.session_state.get('ai_feature_existing_tests', []))
                    st.markdown("### Method 1: Based on Feature Table")
                    st.markdown(f"""
                    - AI will use **all {feat_stories_count} stories** and **{feat_tests_count} test cases**
                      already stored under this feature (not just a subset)
                    - Generate tests based on existing test case formats from the whole feature
                    - If anything is unclear, the AI will ask clarifying questions before generating
                    - Quality: High (learns from the full feature context)
                    """)
                    num_similar = feat_stories_count or 1
                else:
                    st.markdown("### Method 1: Based on Similar Stories")
                    st.markdown("""
                    - AI will find similar stories in ChromaDB
                    - Generate tests based on existing test case formats
                    - Best for: Stories similar to existing ones
                    - Quality: High (learns from examples)
                    """)

                    num_similar = st.number_input(
                        "Number of Similar Stories",
                        min_value=1,
                        max_value=10,
                        value=5,
                        key="num_similar"
                    )

                generate_with_similar = st.button(
                    "Generate from Feature Table" if using_feature_table else "Generate with Similar Stories",
                    type="primary",
                    use_container_width=True,
                    key="gen_with_similar"
                )

            with col2:
                st.markdown("### Method 2: Generate from Scratch")
                st.markdown("""
                - AI generates without referencing similar stories
                - Creates tests based solely on story details
                - Best for: Unique or new features
                - Quality: Good (AI reasoning only)
                """)

                generate_from_scratch = st.button(
                    "Generate from Scratch",
                    use_container_width=True,
                    key="gen_from_scratch"
                )

            # Clicking either button just records the intent + params, then we check
            # with the AI whether it has clarifying questions before actually generating.
            if generate_with_similar:
                st.session_state.ai_clarify_method = 'similar'
                st.session_state.ai_clarify_params = {'num_similar': num_similar, 'num_tests': num_tests_similar}
                st.session_state.pop('ai_clarify_qa_history', None)
                st.session_state.pop('ai_clarify_current_question', None)
                st.session_state.pop('ai_clarify_reasoning', None)
                st.session_state.pop('ai_clarify_answers', None)
                st.session_state.pop('ai_clarify_ready', None)
                st.rerun()

            if generate_from_scratch:
                st.session_state.ai_clarify_method = 'scratch'
                st.session_state.ai_clarify_params = {'num_tests': num_tests_scratch}
                st.session_state.pop('ai_clarify_qa_history', None)
                st.session_state.pop('ai_clarify_current_question', None)
                st.session_state.pop('ai_clarify_reasoning', None)
                st.session_state.pop('ai_clarify_answers', None)
                st.session_state.pop('ai_clarify_ready', None)
                st.rerun()

            # Interactive clarification + generation
            if st.session_state.get('ai_clarify_method'):
                clarify_method = st.session_state.ai_clarify_method
                clarify_params = st.session_state.ai_clarify_params
                feature_decision = st.session_state.get('ai_feature_decision')

                # Determine the similar stories/test cases context (if any) used for clarifying + generation
                if clarify_method == 'similar':
                    if feature_decision == 'use_existing' and st.session_state.get('ai_feature_existing_stories'):
                        context_stories = st.session_state.ai_feature_existing_stories
                        context_tests = st.session_state.ai_feature_existing_tests
                    else:
                        context_stories = st.session_state.get('ai_similar_stories', [])
                        context_tests = []
                else:
                    context_stories = []
                    context_tests = []

                # Step 1: ask the AI one clarifying question at a time. After each answer,
                # the AI is asked again (with the full history) whether it still needs more -
                # there is no fixed question count, it stops as soon as the AI is satisfied.
                if 'ai_clarify_qa_history' not in st.session_state:
                    st.session_state.ai_clarify_qa_history = []
                if 'ai_clarify_answers' not in st.session_state:
                    st.session_state.ai_clarify_answers = {}

                if not st.session_state.get('ai_clarify_ready'):
                    if 'ai_clarify_current_question' not in st.session_state:
                        from ai_test_generator import AITestGenerator
                        clarifier = AITestGenerator()
                        with st.spinner("Checking if anything needs clarification before generating..."):
                            next_q_result = clarifier.generate_next_clarifying_question(
                                story, context_stories, st.session_state.ai_clarify_qa_history
                            )
                        if next_q_result.get('success') and next_q_result.get('needs_more') and next_q_result.get('question'):
                            st.session_state.ai_clarify_current_question = next_q_result['question']
                            st.session_state.ai_clarify_reasoning = next_q_result.get('reasoning', '')
                        else:
                            st.session_state.ai_clarify_current_question = None
                            st.session_state.ai_clarify_ready = True

                    question_item = st.session_state.get('ai_clarify_current_question')

                    if question_item:
                        q_idx = len(st.session_state.ai_clarify_qa_history)
                        question_text = question_item.get('question', '')
                        options = question_item.get('options', []) or []
                        # Drop any AI-provided "other"-like option since we always add our own below
                        options = [o for o in options if o.strip().lower() not in ('other', 'others')]

                        st.markdown("---")
                        st.markdown("###### A Few Quick Questions Before Generating")
                        if st.session_state.get('ai_clarify_reasoning'):
                            st.caption(st.session_state.ai_clarify_reasoning)
                        st.caption(f"Question {q_idx + 1}")

                        with st.form(f"ai_clarify_form_{q_idx}"):
                            st.markdown(f"**{question_text}**")
                            checked_options = []
                            if options:
                                st.caption("Check all that apply, or type your own answer below")
                                for opt_i, opt in enumerate(options):
                                    if st.checkbox(opt, key=f"ai_clarify_opt_{q_idx}_{opt_i}"):
                                        checked_options.append(opt)
                            answer = st.text_input(
                                "Your own answer (optional)" if options else "Your answer",
                                key=f"ai_clarify_input_{q_idx}"
                            )

                            col1, col2, col3 = st.columns(3)
                            with col1:
                                next_clicked = st.form_submit_button("Next", type="primary", use_container_width=True)
                            with col2:
                                skip_clicked = st.form_submit_button("Skip this question", use_container_width=True)
                            with col3:
                                skip_all_clicked = st.form_submit_button("Skip All & Generate", use_container_width=True)

                        if next_clicked:
                            parts = []
                            if checked_options:
                                parts.append(", ".join(checked_options))
                            if answer and answer.strip():
                                parts.append(answer.strip())
                            final_answer = "; ".join(parts) if parts else ""
                            if final_answer:
                                st.session_state.ai_clarify_answers[question_text] = final_answer
                            st.session_state.ai_clarify_qa_history.append({'question': question_text, 'answer': final_answer})
                            st.session_state.pop('ai_clarify_current_question', None)
                            st.rerun()

                        if skip_clicked:
                            st.session_state.ai_clarify_qa_history.append({'question': question_text, 'answer': ''})
                            st.session_state.pop('ai_clarify_current_question', None)
                            st.rerun()

                        if skip_all_clicked:
                            st.session_state.pop('ai_clarify_current_question', None)
                            st.session_state.ai_clarify_ready = True
                            st.rerun()

                # Step 2: run the actual generation once we have answers (or confirmed no questions needed)
                if st.session_state.get('ai_clarify_ready'):
                    clarifications = st.session_state.get('ai_clarify_answers', {})
                    try:
                        if clarify_method == 'similar':
                            num_similar_p = clarify_params['num_similar']
                            num_tests_p = clarify_params['num_tests']

                            if feature_decision == 'use_existing' and st.session_state.get('ai_feature_existing_stories'):
                                from ai_test_generator import AITestGenerator
                                ai_generator = AITestGenerator()
                                feature_stories = st.session_state.ai_feature_existing_stories
                                feature_tests = st.session_state.ai_feature_existing_tests

                                with st.spinner(f"Generating test cases using ALL {len(feature_stories)} stories and {len(feature_tests)} test cases from this feature..."):
                                    gen_result = ai_generator.generate_test_cases(
                                        new_story=story,
                                        similar_stories=feature_stories,
                                        similar_test_cases=feature_tests,
                                        num_test_cases=num_tests_p,
                                        clarifications=clarifications,
                                        use_full_context=True
                                    )

                                if gen_result['success']:
                                    generated_tests = []
                                    for idx, test_case in enumerate(gen_result['test_cases'], 1):
                                        generated_tests.append({
                                            'key': f"{story['story_key']}_AI_TC{idx:03d}",
                                            'title': test_case.get('title', f'Test Case {idx}'),
                                            'steps': test_case.get('steps', []),
                                            'generated_by': 'AI',
                                            'approved': False
                                        })

                                    st.session_state.ai_generated_tests = generated_tests
                                    st.session_state.ai_story = story
                                    st.session_state.ai_similar_stories = feature_stories
                                    st.session_state.ai_generation_method = 'similar'

                                    st.success(f"Generated {len(generated_tests)} test cases using existing feature data!")
                                    for key in ['ai_clarify_method', 'ai_clarify_params', 'ai_clarify_qa_history', 'ai_clarify_current_question', 'ai_clarify_reasoning', 'ai_clarify_answers', 'ai_clarify_ready']:
                                        st.session_state.pop(key, None)
                                    st.rerun()
                                else:
                                    st.error(f"Generation failed: {gen_result.get('error', 'Unknown error')}")
                            else:
                                from ai_workflow import AITestGenerationWorkflow
                                workflow = AITestGenerationWorkflow()

                                with st.spinner("Generating test cases based on similar stories..."):
                                    result = workflow.generate_tests_for_story(
                                        story_id=story['story_key'],
                                        num_similar_stories=num_similar_p,
                                        num_test_cases=num_tests_p,
                                        clarifications=clarifications,
                                        project_key=project_name or None
                                    )

                                if result['success']:
                                    st.session_state.ai_generated_tests = result['generated_tests']
                                    st.session_state.ai_story = result['story']
                                    st.session_state.ai_similar_stories = result['similar_stories']
                                    st.session_state.ai_generation_method = 'similar'

                                    st.success(f"Generated {len(result['generated_tests'])} test cases using similar stories!")
                                    for key in ['ai_clarify_method', 'ai_clarify_params', 'ai_clarify_qa_history', 'ai_clarify_current_question', 'ai_clarify_reasoning', 'ai_clarify_answers', 'ai_clarify_ready']:
                                        st.session_state.pop(key, None)
                                    st.rerun()
                                else:
                                    error_msg = result.get('error', 'Unknown error')

                                    if "No test cases found for similar stories" in error_msg or "No test cases available in database" in error_msg:
                                        st.error(error_msg)

                                        st.markdown("---")
                                        st.subheader("What Happened:")

                                        st.info("""
                                        The system found similar stories, but they don't have test cases to use as reference format.

                                        The AI needs existing test cases from similar stories to learn the format and structure.
                                        """)

                                        st.markdown("---")
                                        st.subheader("What to do next:")

                                        col1, col2 = st.columns(2)

                                        with col1:
                                            st.markdown("### Option 1: Import Stories with Test Cases")
                                            st.success("""
                                            Recommended for high quality

                                            Go to Import Story tab and import stories that have test cases.

                                            Steps:
                                            1. Enter a Story ID that has test cases (e.g., AGRDIG-3059)
                                            2. Click Import Story
                                            3. Verify it shows "Has Test Cases: Yes"
                                            4. Come back to this tab and try again

                                            Why: The AI will use those test cases as reference format to generate high-quality tests.
                                            """)

                                        with col2:
                                            st.markdown("### Option 2: Generate from Scratch")
                                            st.warning("""
                                            Quick but lower quality

                                            Use the Generate from Scratch button below instead.

                                            Steps:
                                            1. Scroll down to "Generate from Scratch" section
                                            2. Set number of test cases
                                            3. Click Generate from Scratch

                                            Note: This generates without reference format, so quality may vary.
                                            """)
                                    else:
                                        st.error(f"Generation failed: {error_msg}")
                        else:
                            from ai_test_generator import AITestGenerator
                            ai_generator = AITestGenerator()
                            num_tests_p = clarify_params['num_tests']

                            with st.spinner("Generating test cases from scratch..."):
                                ai_result = ai_generator.generate_test_cases(
                                    new_story=story,
                                    similar_stories=[],
                                    similar_test_cases=[],
                                    num_test_cases=num_tests_p,
                                    clarifications=clarifications
                                )

                            if ai_result['success']:
                                generated_tests = []
                                for idx, test_case in enumerate(ai_result['test_cases'], 1):
                                    generated_tests.append({
                                        'key': f"{story['story_key']}_AI_TC{idx:03d}",
                                        'title': test_case.get('title', f'Test Case {idx}'),
                                        'steps': test_case.get('steps', []),
                                        'generated_by': 'AI',
                                        'approved': False
                                    })

                                st.session_state.ai_generated_tests = generated_tests
                                st.session_state.ai_story = story
                                st.session_state.ai_similar_stories = []
                                st.session_state.ai_generation_method = 'scratch'

                                st.success(f"Generated {len(generated_tests)} test cases from scratch!")
                                for key in ['ai_clarify_method', 'ai_clarify_params', 'ai_clarify_qa_history', 'ai_clarify_current_question', 'ai_clarify_reasoning', 'ai_clarify_answers', 'ai_clarify_ready']:
                                    st.session_state.pop(key, None)
                                st.rerun()
                            else:
                                st.error(f"Generation failed: {ai_result.get('error')}")

                    except Exception as e:
                        st.error(f"Error: {str(e)}")
                        st.exception(e)

    # Step 5: Display Generated Tests
    if 'ai_generated_tests' in st.session_state and st.session_state.ai_generated_tests:
        st.markdown("---")
        st.markdown("###### Review and Approve Generated Tests")

        # Show generation method info
        method = st.session_state.get('ai_generation_method', 'unknown')
        if method == 'similar':
            st.info(f"Generated using {len(st.session_state.get('ai_similar_stories', []))} similar stories as reference")

            # Display similar stories
            if st.session_state.get('ai_similar_stories'):
                with st.expander(f"Similar Stories Used", expanded=False):
                    for idx, sim_story in enumerate(st.session_state.ai_similar_stories, 1):
                        similarity = sim_story.get('similarity_score', 0) * 100
                        st.markdown(f"{idx}. **{sim_story.get('story_key')}**: {sim_story.get('title', 'N/A')} (Similarity: {similarity:.1f}%)")
        else:
            st.info("Generated from scratch based on story details only")
        st.markdown("### Generated Test Cases")

        # Allow user to select/deselect test cases
        approved_tests = []

        for idx, test_case in enumerate(st.session_state.ai_generated_tests):
            # Check if this test case is in edit mode
            edit_mode_key = f"edit_mode_{idx}"
            if edit_mode_key not in st.session_state:
                st.session_state[edit_mode_key] = False

            with st.expander(f"{test_case['title']}", expanded=(idx == 0 or st.session_state[edit_mode_key])):
                col1, col2 = st.columns([3, 1])

                with col1:
                    # Edit mode
                    if st.session_state[edit_mode_key]:
                        st.markdown("### Editing Test Case")

                        # Editable title
                        edited_title = st.text_input(
                            "Test Case Title",
                            value=test_case['title'],
                            key=f"edit_title_{idx}"
                        )

                        st.markdown("**Test Steps:**")

                        # Editable steps
                        edited_steps = []
                        steps = test_case.get('steps', [])

                        for step_idx, step in enumerate(steps):
                            st.markdown(f"**Step {step_idx + 1}:**")
                            step_col1, step_col2 = st.columns([1, 1])

                            with step_col1:
                                action = st.text_area(
                                    "Action",
                                    value=step.get('Action', ''),
                                    key=f"edit_action_{idx}_{step_idx}",
                                    height=80
                                )
                                data = st.text_input(
                                    "Data",
                                    value=step.get('Data', ''),
                                    key=f"edit_data_{idx}_{step_idx}"
                                )

                            with step_col2:
                                expected = st.text_area(
                                    "Expected Result",
                                    value=step.get('Expected Result', ''),
                                    key=f"edit_expected_{idx}_{step_idx}",
                                    height=80
                                )

                            edited_steps.append({
                                'Step': step_idx + 1,
                                'Action': action,
                                'Data': data,
                                'Expected Result': expected
                            })

                            st.markdown("---")

                        # Save and Cancel buttons
                        save_col1, save_col2 = st.columns(2)

                        # Initialize confirmation state
                        confirm_key = f"confirm_save_{idx}"
                        if confirm_key not in st.session_state:
                            st.session_state[confirm_key] = False

                        with save_col1:
                            if st.button(" Save Changes", key=f"save_{idx}", use_container_width=True, type="primary"):
                                st.session_state[confirm_key] = True
                                st.rerun()

                        with save_col2:
                            if st.button(" Cancel", key=f"cancel_{idx}", use_container_width=True):
                                st.session_state[edit_mode_key] = False
                                st.session_state[confirm_key] = False
                                st.rerun()

                        # Show confirmation dialog
                        if st.session_state[confirm_key]:
                            st.markdown("---")
                            st.warning(" **Confirm Save**")
                            st.info("Are you sure you want to save the changes to this test case?")

                            conf_col1, conf_col2, conf_col3 = st.columns([1, 1, 2])

                            with conf_col1:
                                if st.button(" Yes, Save", key=f"confirm_yes_{idx}", use_container_width=True, type="primary"):
                                    # Update the test case in session state
                                    st.session_state.ai_generated_tests[idx]['title'] = edited_title
                                    st.session_state.ai_generated_tests[idx]['steps'] = edited_steps
                                    st.session_state[edit_mode_key] = False
                                    st.session_state[confirm_key] = False

                                    # Show success message using toast
                                    st.toast(" Test case saved successfully!", icon="")
                                    st.success(" Changes saved successfully!")
                                    time.sleep(1)
                                    st.rerun()

                            with conf_col2:
                                if st.button(" No, Cancel", key=f"confirm_no_{idx}", use_container_width=True):
                                    st.session_state[confirm_key] = False
                                    st.rerun()

                    # Display mode
                    else:
                        st.markdown("**Test Steps:**")

                        steps_df = pd.DataFrame(test_case['steps'])
                        if not steps_df.empty:
                            st.dataframe(
                                steps_df,
                                use_container_width=True,
                                hide_index=True
                            )

                with col2:
                    # Approval checkbox
                    is_approved = st.checkbox(
                        "Approve",
                        value=True,
                        key=f"approve_{idx}",
                        help="Select to include this test case",
                        disabled=st.session_state[edit_mode_key]
                    )

                    # Edit button
                    if st.button(" Edit", key=f"edit_btn_{idx}", disabled=st.session_state[edit_mode_key], use_container_width=True):
                        st.session_state[edit_mode_key] = True
                        st.rerun()

                if is_approved and not st.session_state[edit_mode_key]:
                    approved_tests.append(test_case)

        # Action buttons for approved tests
        st.markdown("---")

        col1, col2, col3, col4 = st.columns([2, 1, 1, 1])

        with col1:
            st.info(f"{len(approved_tests)} of {len(st.session_state.ai_generated_tests)} test cases approved")

        with col2:
            if st.button("Regenerate All", use_container_width=True):
                del st.session_state.ai_generated_tests
                st.rerun()

        with col3:
            save_to_chroma_clicked = st.button(
                " Save to ChromaDB",
                type="primary",
                use_container_width=True,
                disabled=len(approved_tests) == 0,
                help="Store approved test cases (and the story) in ChromaDB, tagged under the Feature if one was provided"
            )

        with col4:
            # Download Excel button
            if len(approved_tests) > 0:
                # Generate Excel file
                try:
                    from io import BytesIO
                    from datetime import datetime

                    rows = []
                    rec_id = 1
                    story_key = st.session_state.ai_story['story_key']

                    for tc_idx, test_case in enumerate(approved_tests, 1):
                        test_title = test_case['title']
                        test_key = test_case.get('key', f"{story_key}_AI_TC{tc_idx:03d}")

                        steps = test_case.get('steps', [])

                        if steps:
                            for step_idx, step in enumerate(steps, 1):
                                rows.append({
                                    'RecID': rec_id,
                                    'Story ID': story_key,
                                    'Test Case ID': test_key,
                                    'Title': test_title if step_idx == 1 else '',
                                    'Step #': step_idx,
                                    'Action': step.get('Action', ''),
                                    'Data': step.get('Data', ''),
                                    'Expected Result': step.get('Expected Result', '')
                                })
                                rec_id += 1

                        # Add blank row between test cases
                        if tc_idx < len(approved_tests):
                            rows.append({k: '' for k in ['RecID', 'Story ID', 'Test Case ID', 'Title', 'Step #', 'Action', 'Data', 'Expected Result']})
                            rec_id += 1

                    df = pd.DataFrame(rows)

                    # Create Excel file in memory
                    output = BytesIO()
                    with pd.ExcelWriter(output, engine='openpyxl') as writer:
                        df.to_excel(writer, sheet_name='Test Cases', index=False)
                        worksheet = writer.sheets['Test Cases']
                        for idx, col in enumerate(df.columns):
                            max_length = max(df[col].astype(str).apply(len).max(), len(col)) + 2
                            worksheet.column_dimensions[chr(65 + idx)].width = min(max_length, 80)

                    excel_data = output.getvalue()

                    st.download_button(
                        label="Download Excel",
                        data=excel_data,
                        file_name=f"ai_test_cases_{story_key}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        type="secondary",
                        use_container_width=True
                    )
                except Exception as e:
                    st.button("Download Excel", disabled=True, use_container_width=True, help=f"Error: {str(e)}")
            else:
                st.button("Download Excel", disabled=True, use_container_width=True)

        # Handle "Save to ChromaDB" — stores the story + approved test cases, tagged
        # under the Feature (if a Feature Name was provided in Step 1).
        if save_to_chroma_clicked and len(approved_tests) > 0:
            try:
                from chroma_storage import ChromaTestCaseStorage

                chroma = ChromaTestCaseStorage()
                ai_story = st.session_state.ai_story
                story_key = ai_story['story_key']
                project_key = (st.session_state.get('ai_project_name', '').strip()
                              or (story_key.split('-')[0] if '-' in story_key else ''))
                feature_name = st.session_state.get('ai_feature_name', '').strip()

                feature_id = None
                if feature_name:
                    # Reuse an existing feature with this name under the project, else create one
                    matching_feature = next(
                        (f for f in chroma.get_features_by_project(project_key)
                         if f.get('feature_name', '').lower() == feature_name.lower()),
                        None
                    )
                    if matching_feature:
                        feature_id = matching_feature.get('feature_id')
                    else:
                        import re as _re
                        slug = _re.sub(r'[^a-z0-9]+', '-', feature_name.lower()).strip('-')
                        feature_id = f"{project_key}-{slug}"
                        chroma.store_feature(feature_id, project_key, feature_name)

                tag_kwargs = {'project_key': project_key}
                if feature_id:
                    tag_kwargs['feature_id'] = feature_id
                    tag_kwargs['feature_name'] = feature_name

                chroma.store_story(
                    story_key=story_key,
                    summary=ai_story.get('title', ''),
                    description=ai_story.get('description', ''),
                    test_case_count=len(approved_tests),
                    update_existing=True,
                    acceptance_criteria=ai_story.get('acceptance_criteria', ''),
                    **tag_kwargs
                )

                for tc_idx, test_case in enumerate(approved_tests, 1):
                    test_key = test_case.get('key', f"{story_key}_AI_TC{tc_idx:03d}")
                    chroma.store_test_case_with_steps(
                        test_key=test_key,
                        story_key=story_key,
                        summary=test_case['title'],
                        steps=test_case.get('steps', []),
                        update_existing=True,
                        **tag_kwargs
                    )

                if feature_id:
                    chroma.update_feature_counts(feature_id)
                    st.success(
                        f" Saved {len(approved_tests)} test case(s) and story {story_key} to ChromaDB, "
                        f"tagged under feature '{feature_name}'."
                    )
                else:
                    st.success(
                        f" Saved {len(approved_tests)} test case(s) and story {story_key} to ChromaDB "
                        f"(no Feature Name was provided, so it wasn't tagged to a specific feature)."
                    )

            except Exception as e:
                st.error(f"Error saving to ChromaDB: {str(e)}")
                st.exception(e)


if __name__ == "__main__":
    main()
