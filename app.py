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
    page_title="Jira Test Case Generator",
    layout="wide",
    initial_sidebar_state="expanded"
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
    if adf_content.get("type") != "doc" and "content" not in adf_content:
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
            indent = "  " * level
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
            panel_emoji = {"info": "ℹ️", "note": "📝", "warning": "⚠️", "error": "❌", "success": "✅"}
            emoji = panel_emoji.get(panel_type, "📌")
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
    """Setup Jira connection in sidebar"""
    st.sidebar.title(" Configuration")
    
    with st.sidebar.expander("Jira Settings", expanded=True):
        jira_url = st.text_input(
            "Jira Base URL",
            value=Config.JIRA_BASE_URL,
            placeholder="https://your-domain.atlassian.net",
            help="Your Jira instance URL"
        )
        
        jira_email = st.text_input(
            "Email",
            value=Config.JIRA_EMAIL,
            placeholder="your-email@example.com",
            help="Your Jira account email"
        )
        
        jira_token = st.text_input(
            "API Token",
            value=Config.JIRA_API_TOKEN,
            type="password",
            placeholder="Your Jira API token",
            help="Generate from: https://id.atlassian.com/manage-profile/security/api-tokens"
        )
        
        if st.button("Connect to Jira", type="primary"):
            if jira_url and jira_email and jira_token:
                try:
                    st.session_state.jira_service = JiraService(jira_url, jira_email, jira_token)
                    st.success("Connected to Jira successfully!")
                except Exception as e:
                    st.error(f"Connection failed: {str(e)}")
            else:
                st.warning("Please fill in all fields")
    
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
        st.write("")  # Spacing
        st.write("")  # Spacing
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
        st.write("")  # Spacing
        st.write("")  # Spacing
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
                        fields=None,  # None means fetch all fields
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
            st.markdown(f"**Status:** :blue[{status_name}]")
        with col3:
            priority_name = (fields.get("priority") or {}).get("name", "N/A")
            st.markdown(f"**Priority:** :orange[{priority_name}]")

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

        # Find acceptance criteria field by looking for ADF fields with bullet lists
        # Strategy: Find all ADF fields, parse them, and identify which one has AC content

        # Skip these fields (not AC)
        skip_fields = ["attachment", "customfield_10223", "description"]

        potential_ac_fields = []

        for key in fields.keys():
            # Skip known non-AC fields
            if key.lower() in [f.lower() for f in skip_fields]:
                continue

            field_value = fields[key]

            # Look for ADF format fields (type: "doc")
            if isinstance(field_value, dict) and field_value.get('type') == 'doc':
                # Try to parse and check if it has bullet list content
                try:
                    # Check if the ADF contains bulletList nodes
                    content = field_value.get('content', [])
                    has_bullet_list = False

                    for node in content:
                        if node.get('type') == 'bulletList':
                            has_bullet_list = True
                            break

                    if has_bullet_list:
                        # Parse to get text length
                        parsed = parse_adf_to_text(field_value)
                        if parsed and len(parsed.strip()) > 20:
                            potential_ac_fields.append({
                                'field_name': key,
                                'content': field_value,
                                'parsed': parsed,
                                'length': len(parsed)
                            })
                except:
                    continue

        # Use the longest ADF field with bullet lists as AC
        if potential_ac_fields:
            # Sort by length (longest first) - AC is usually substantial
            potential_ac_fields.sort(key=lambda x: x['length'], reverse=True)
            best_match = potential_ac_fields[0]

            ac_field_name = best_match['field_name']
            acceptance_criteria = best_match['content']
            if ac_field_name in rendered_fields:
                acceptance_criteria_rendered = rendered_fields[ac_field_name]

        # Debug: Show what field was found (only in debug mode)
        # Uncomment this section if you need to debug field detection
        # if ac_field_name:
        #     with st.expander("Debug: Field Information", expanded=False):
        #         st.write(f"**Field Name:** `{ac_field_name}`")
        #         st.write(f"**Has Rendered Version:** {acceptance_criteria_rendered is not None}")
        #         st.write(f"**Has Raw Version:** {acceptance_criteria is not None}")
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


def display_chromadb_viewer():
    """Display ChromaDB stored test cases"""
    st.header("📊 ChromaDB Test Cases Viewer")

    st.info("View and search test cases stored in ChromaDB")

    try:
        from chroma_storage import ChromaTestCaseStorage

        storage = ChromaTestCaseStorage()
        stats = storage.get_statistics()

        # Display statistics
        col1, col2 = st.columns(2)

        with col1:
            st.metric("Total Test Cases in ChromaDB", stats['total_test_cases'])

        with col2:
            st.metric("Collection Name", stats['collection_name'])

        # Add Clear ChromaDB button
        if st.button("🗑️ Clear All ChromaDB Data", type="secondary"):
            if st.session_state.get('confirm_clear'):
                storage.collection.delete(ids=storage.collection.get()['ids'])
                st.success("✅ All ChromaDB data cleared!")
                st.session_state.confirm_clear = False
                st.rerun()
            else:
                st.session_state.confirm_clear = True
                st.warning("⚠️ Click again to confirm deletion of all data!")

        st.markdown("---")

        # Get all test cases
        if stats['total_test_cases'] > 0:
            st.subheader("Stored Test Cases")

            all_cases = storage.get_all_test_cases()

            # Display as table
            df_list = []
            for idx, case in enumerate(all_cases, 1):
                metadata = case.get('metadata', {})
                df_list.append({
                    'S.No': idx,
                    'Test Case ID': metadata.get('test_case_id', 'N/A'),
                    'Title': metadata.get('title', 'N/A'),
                    'Plan ID': metadata.get('plan_id', 'N/A'),
                    'Steps': metadata.get('step_count', '0'),
                    'Stored On': metadata.get('timestamp', 'N/A')[:10] if metadata.get('timestamp') else 'N/A'
                })

            df = pd.DataFrame(df_list)
            st.dataframe(df, width='stretch', height=400)

            # Show document content for selected test case
            st.markdown("---")
            st.subheader("📄 View Test Case Details")

            if all_cases:
                selected_idx = st.selectbox(
                    "Select a test case to view details:",
                    range(len(all_cases)),
                    format_func=lambda i: f"TC {all_cases[i]['metadata'].get('test_case_id')} - {all_cases[i]['metadata'].get('title', 'N/A')}"
                )

                if selected_idx is not None:
                    selected_case = all_cases[selected_idx]
                    st.markdown("**Full Test Case Content:**")
                    st.text_area(
                        "Document Content",
                        value=selected_case.get('document', ''),
                        height=400,
                        disabled=True
                    )

            # Search functionality
            st.markdown("---")
            st.subheader("🔍 Semantic Search")

            col1, col2 = st.columns([3, 1])

            with col1:
                search_query = st.text_input(
                    "Search Query",
                    placeholder="e.g., login functionality, payment processing, order creation",
                    help="Search test cases using natural language"
                )

            with col2:
                st.write("")
                st.write("")
                search_button = st.button("Search", type="primary", width='stretch')

            if search_button and search_query:
                with st.spinner("Searching..."):
                    results = storage.search_test_cases(search_query, n_results=10)

                    if results:
                        st.success(f"✅ Found {len(results)} matching test cases")

                        for idx, result in enumerate(results, 1):
                            metadata = result.get('metadata', {})
                            similarity = result.get('similarity_score', 0)

                            with st.expander(f"#{idx} - TC {metadata.get('test_case_id')} - {metadata.get('title', 'N/A')} (Similarity: {similarity:.2%})"):
                                st.markdown(f"**Test Case ID:** {metadata.get('test_case_id')}")
                                st.markdown(f"**Title:** {metadata.get('title')}")
                                st.markdown(f"**Plan ID:** {metadata.get('plan_id')}")
                                st.markdown(f"**Steps:** {metadata.get('step_count')}")
                                st.markdown("---")
                                st.markdown("**Test Case Details:**")
                                st.text(result.get('document', '')[:800] + "...")
                    else:
                        st.warning("No matching test cases found")

            # Clear database option
            st.markdown("---")
            st.subheader("⚠️ Database Management")

            if st.button("🗑️ Clear All Test Cases", type="secondary"):
                if st.checkbox("I confirm I want to delete all test cases"):
                    storage.clear_collection()
                    st.success("✅ All test cases cleared from ChromaDB")
                    st.rerun()
        else:
            st.info("No test cases stored in ChromaDB yet. Go to 'Xray Test Cases' tab to fetch and store test cases.")

    except Exception as e:
        st.error(f"Error accessing ChromaDB: {str(e)}")
        import traceback
        with st.expander("Error Details"):
            st.code(traceback.format_exc())


def display_xray_test_cases_section():
    """Display Xray test case extraction section"""
    st.header("🧪 Fetch Test Cases from Xray")

    st.info("💡 Enter a Story ID (e.g., EAG-3306) - the app will automatically find linked Test Executions and fetch all test cases with steps.")

    # Display configuration
    col1, col2 = st.columns([1, 1])

    with col1:
        st.write(f"**JIRA URL:** {Config.JIRA_BASE_URL}")
        is_valid, error_msg = Config.validate_xray_config()
        if is_valid:
            st.write("**Xray API:** ✅ Configured")
        else:
            st.warning(f"⚠️ Xray API: {error_msg}")

    with col2:
        try:
            from chroma_storage import ChromaTestCaseStorage
            chroma_storage = ChromaTestCaseStorage()
            stats = chroma_storage.get_statistics()
            st.metric("Test Cases in ChromaDB", stats['total_test_cases'])
            st.markdown('<a href="/ChromaDB_Viewer" target="_blank">🔗 View ChromaDB Viewer</a>', unsafe_allow_html=True)
        except:
            st.metric("Test Cases in ChromaDB", "N/A")
            st.markdown('<a href="/ChromaDB_Viewer" target="_blank">🔗 View ChromaDB Viewer</a>', unsafe_allow_html=True)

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
        fetch_tests = st.button("🔍 Fetch Test Cases", type="primary", width='stretch')

    if fetch_tests and story_id:
        with st.spinner(f"Fetching story {story_id} and linked test executions..."):
            try:
                # Step 1: Fetch story from JIRA
                jira_service = st.session_state.jira_service
                story = jira_service.get_issue(story_id)

                if not story:
                    st.error(f"❌ Story {story_id} not found")
                else:
                    fields = story.get('fields', {})

                    # Display story info
                    st.success(f"✅ Story {story_id} found: {fields.get('summary', 'N/A')}")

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
                        st.warning(f"⚠️ No Test Executions found linked to story {story_id}")
                        st.info("💡 Make sure the story has Sub-Test Execution subtasks linked to it.")
                    else:
                        # Display found test executions
                        st.info(f"📋 Found {len(test_executions)} Test Execution(s):")
                        for te in test_executions:
                            st.write(f"  • {te['key']} - {te['summary']}")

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

                                st.success(f"✅ Successfully fetched {len(test_cases)} test cases from Test Execution {test_execution_id}")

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

                                # Extract acceptance criteria (custom field)
                                # Use the same logic as Story Details page - find ADF fields with bullet lists
                                acceptance_criteria = ''
                                skip_fields = ["attachment", "customfield_10223", "description"]
                                potential_ac_fields = []

                                for key in fields.keys():
                                    # Skip known non-AC fields
                                    if key.lower() in [f.lower() for f in skip_fields]:
                                        continue

                                    field_value = fields[key]

                                    # Look for ADF format fields (type: "doc")
                                    if isinstance(field_value, dict) and field_value.get('type') == 'doc':
                                        try:
                                            # Check if the ADF contains bulletList nodes
                                            content = field_value.get('content', [])
                                            has_bullet_list = False

                                            for node in content:
                                                if node.get('type') == 'bulletList':
                                                    has_bullet_list = True
                                                    break

                                            if has_bullet_list:
                                                # Parse to get text
                                                parsed = parse_adf_to_text(field_value)
                                                if parsed and len(parsed.strip()) > 20:
                                                    potential_ac_fields.append({
                                                        'field_name': key,
                                                        'parsed': parsed,
                                                        'length': len(parsed)
                                                    })
                                        except:
                                            continue

                                # Use the longest ADF field with bullet lists as AC
                                if potential_ac_fields:
                                    potential_ac_fields.sort(key=lambda x: x['length'], reverse=True)
                                    acceptance_criteria = potential_ac_fields[0]['parsed']

                                st.session_state.xray_story_description = description
                                st.session_state.xray_story_acceptance_criteria = acceptance_criteria
                            else:
                                st.warning(f"No test cases found in Test Execution {test_execution_id}")

            except Exception as e:
                st.error(f"❌ Error: {str(e)}")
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
            st.subheader(f"📖 Story: {story_id}")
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
            st.markdown("&nbsp;", unsafe_allow_html=True)  # Spacing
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
                    📊 View ChromaDB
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
        if 'xray_excel_data' not in st.session_state or st.session_state.get('xray_excel_exec_id') != test_exec_id:
            try:
                from xray_client import XrayCloudClient
                xray_client = XrayCloudClient()
                excel_file = xray_client.export_to_excel(test_cases, story_id=story_id)

                with open(excel_file, 'rb') as f:
                    st.session_state.xray_excel_data = f.read()
                    st.session_state.xray_excel_exec_id = test_exec_id
            except Exception as e:
                st.error(f"❌ Error preparing Excel: {str(e)}")

        col1, col2 = st.columns(2)

        with col1:
            # Show download button
            if st.session_state.get('xray_excel_data'):
                from datetime import datetime
                st.download_button(
                    label="📥 Download Excel",
                    data=st.session_state.xray_excel_data,
                    file_name=f"xray_test_cases_{test_exec_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="primary",
                    width='stretch',
                    key="xray_excel_download_btn"
                )

        with col2:
            if st.button("💾 Store in ChromaDB", type="secondary", width='stretch', key="xray_store_chromadb_btn"):
                try:
                    from chroma_storage import ChromaTestCaseStorage
                    chroma_storage = ChromaTestCaseStorage()

                    # Store using new 3-collection architecture (always update existing)
                    with st.spinner("Storing in ChromaDB (3-Collection Architecture)..."):
                        # Get story information from session state
                        story_id_from_session = st.session_state.get('xray_story_id', story_id)
                        story_title = st.session_state.get('xray_story_summary', 'No title')
                        story_description = st.session_state.get('xray_story_description', '')
                        story_acceptance_criteria = st.session_state.get('xray_story_acceptance_criteria', '')

                        # Get test execution IDs from session state
                        test_exec_id = st.session_state.get('xray_test_exec_id', '')

                        # Combine description and acceptance criteria
                        full_description = f"Description:\n{story_description}\n\nAcceptance Criteria:\n{story_acceptance_criteria}"

                        # Clean console output
                        print(f"\nStory Key: {story_id_from_session}")
                        print(f"Story Title: {story_title}")
                        print(f"Sub Execution: {test_exec_id}")
                        print(f"Test Case Count: {len(test_cases)}\n")

                        # Store in 3 collections (update existing by default)
                        result = chroma_storage.store_complete_story_with_tests(
                            story_key=story_id_from_session,
                            story_summary=story_title,
                            story_description=full_description,
                            test_cases_list=test_cases,
                            update_existing=True  # Always update if exists
                        )

                    # Create detailed result message with breakdown
                    story_skipped = 1 - result['story_added'] - result['story_updated']
                    tc_skipped = len(test_cases) - result['test_cases_added'] - result['test_cases_updated']

                    # Count total test steps
                    total_steps = sum(len(tc.get('steps', [])) for tc in test_cases)
                    steps_skipped = total_steps - result['test_steps_added'] - result['test_steps_updated']

                    # Build detailed message
                    message = "📊 **ChromaDB Storage Results:**\n\n"
                    message += f"**Stories:** {result['story_added']} added, {result['story_updated']} updated, {story_skipped} skipped\n\n"
                    message += f"**Test Cases:** {result['test_cases_added']} added, {result['test_cases_updated']} updated, {tc_skipped} skipped\n\n"
                    message += f"**Test Steps:** {result['test_steps_added']} added, {result['test_steps_updated']} updated, {steps_skipped} skipped"

                    st.session_state.xray_chroma_check_result = message

                    # Show balloons only if something was added
                    total_added = result['story_added'] + result['test_cases_added'] + result['test_steps_added']
                    if total_added > 0:
                        st.balloons()

                except Exception as e:
                    st.error(f"❌ Error: {str(e)}")
                    import traceback
                    with st.expander("Error Details"):
                        st.code(traceback.format_exc())

    # Display persistent check result message OUTSIDE columns (below buttons, above table)
    if st.session_state.get('xray_chroma_check_result'):
        st.markdown(st.session_state.xray_chroma_check_result)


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
        st.write("")  # Spacing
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
                default=all_issue_types,  # Default to ALL types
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
                batch_size = 100  # Jira Cloud hard limit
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
                total = len(all_issues)  # Since the new API doesn't return total, use actual count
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
            "My Open Issues": "assignee = currentUser() AND status != Done",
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


# Removed Azure DevOps Test Suite Mapping Section
# This functionality was replaced with Xray Test Cases integration

def _old_azure_devops_mapping_removed(jira_service: JiraService):
    """Display Story to Test Suite mapping section"""
    st.header("🔗 Map JIRA Story to Azure Test Suite")

    st.info("💡 Link a JIRA story to a specific Azure DevOps Test Suite to maintain traceability between requirements and test cases.")

    # Step 1: Fetch JIRA Story
    st.subheader("Step 1: Fetch JIRA Story")

    col1, col2 = st.columns([3, 1])

    with col1:
        story_id = st.text_input(
            "JIRA Story ID",
            placeholder="e.g., EAG-3010",
            help="Enter the JIRA story key",
            key="story_mapping_story_id"
        )

    with col2:
        st.write("")  # Spacing
        st.write("")  # Spacing
        fetch_story_btn = st.button("🔍 Fetch Story", type="primary", width='stretch', key="fetch_story_for_mapping")

    # Fetch story details
    if fetch_story_btn and story_id:
        with st.spinner(f"Fetching story {story_id}..."):
            try:
                issue = jira_service.get_issue(story_id)

                if issue:
                    # Extract fields from dictionary response
                    fields = issue.get('fields', {})

                    # Store in session state
                    st.session_state.mapping_story = {
                        'key': issue.get('key', story_id),
                        'summary': fields.get('summary', 'N/A'),
                        'status': fields.get('status', {}).get('name', 'N/A'),
                        'assignee': fields.get('assignee', {}).get('displayName', 'Unassigned') if fields.get('assignee') else 'Unassigned',
                        'issue_type': fields.get('issuetype', {}).get('name', 'N/A')
                    }
                    st.success(f"✅ Story {story_id} fetched successfully!")
                else:
                    st.error(f"❌ Story {story_id} not found")

            except Exception as e:
                st.error(f"❌ Error fetching story: {str(e)}")

    # Display story details if available
    if st.session_state.get('mapping_story'):
        story = st.session_state.mapping_story

        st.markdown("---")

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Story Key", story['key'])

        with col2:
            st.metric("Type", story['issue_type'])

        with col3:
            st.metric("Status", story['status'])

        with col4:
            st.metric("Assignee", story['assignee'])

        st.markdown(f"**Title:** {story['summary']}")

        # Step 2: Map to Test Suite
        st.markdown("---")
        st.subheader("Step 2: Link to Azure DevOps Test Suite")

        # First: Test Plan ID
        col1, col2 = st.columns([3, 1])

        with col1:
            test_plan_id = st.text_input(
                "Azure Test Plan ID",
                placeholder="e.g., 1401603",
                help="Enter the Azure DevOps Test Plan ID that contains the test suite",
                key="story_mapping_plan_id"
            )

        # Show Test Suite ID input only after Test Plan ID is entered
        if test_plan_id:
            st.caption("ℹ️ **Note:** The Test Suite ID is the specific suite within the plan.")

            col1, col2 = st.columns([3, 1])

            with col1:
                test_suite_id = st.text_input(
                    "Azure Test Suite ID",
                    placeholder="e.g., 1401605, 1401611",
                    help="Enter the Azure DevOps Test Suite ID (not Plan ID)",
                    key="story_mapping_suite_id"
                )

            with col2:
                st.write("")  # Spacing
                st.write("")  # Spacing
                fetch_tests_btn = st.button("📋 Fetch Test Cases", type="primary", width='stretch', key="fetch_tests_for_mapping")
        else:
            fetch_tests_btn = False
            test_suite_id = None

        # Fetch test cases from suite
        if fetch_tests_btn and test_suite_id and test_plan_id:
            with st.spinner(f"Fetching test cases from suite {test_suite_id}..."):
                try:
                    from azure_devops_client import AzureDevOpsClient
                    ado_client = AzureDevOpsClient()

                    # Get test cases in suite
                    suite_test_cases = ado_client.get_test_cases_in_suite(int(test_plan_id), int(test_suite_id))

                    if suite_test_cases:
                        st.success(f"✅ Found {len(suite_test_cases)} test case(s) in suite {test_suite_id}")

                        # Fetch full details with steps
                        test_cases_with_steps = []
                        progress_bar = st.progress(0)
                        status_text = st.empty()

                        for idx, tc in enumerate(suite_test_cases):
                            status_text.text(f"Fetching test case {idx + 1} of {len(suite_test_cases)}...")
                            progress_bar.progress((idx + 1) / len(suite_test_cases))

                            tc_details = ado_client.get_test_case_with_steps(tc['id'])
                            steps = ado_client.parse_test_steps(tc_details)

                            test_cases_with_steps.append({
                                'id': tc['id'],
                                'title': tc_details.get('fields', {}).get('System.Title', tc['name']),
                                'steps': steps,
                                'step_count': len(steps)
                            })

                        progress_bar.empty()
                        status_text.empty()

                        # Store in session state
                        st.session_state.mapping_test_cases = test_cases_with_steps
                        st.session_state.mapping_suite_id = test_suite_id
                        st.session_state.mapping_plan_id = test_plan_id

                    else:
                        st.warning(f"⚠️ No test cases found in suite {test_suite_id}")

                except Exception as e:
                    st.error(f"❌ Error fetching test cases: {str(e)}")
                    import traceback
                    with st.expander("Error Details"):
                        st.code(traceback.format_exc())

        # Display test cases if available
        if st.session_state.get('mapping_test_cases'):
            test_cases = st.session_state.mapping_test_cases

            st.markdown("---")
            st.subheader(f"📋 Test Cases in Suite {st.session_state.mapping_suite_id}")

            # Summary metrics
            col1, col2, col3, col4 = st.columns(4)

            with col1:
                st.metric("Total Test Cases", len(test_cases))

            with col2:
                total_steps = sum(tc['step_count'] for tc in test_cases)
                st.metric("Total Steps", total_steps)

            with col3:
                st.metric("Test Suite ID", st.session_state.mapping_suite_id)

            with col4:
                st.write("")  # Spacing
                st.write("")  # Spacing
                st.link_button("📊 View ChromaDB", "/ChromaDB_Viewer", width='stretch')

            # Display table
            df_list = []
            for idx, tc in enumerate(test_cases, start=1):
                df_list.append({
                    'S.No': idx,
                    'Test Case ID': tc.get('id'),
                    'Title': tc.get('title'),
                    'Steps': tc.get('step_count')
                })

            df = pd.DataFrame(df_list)
            st.dataframe(df, width='stretch', height=400, hide_index=True)

            # Export and Storage options with Story mapping
            st.markdown("---")

            # Generate Excel file once and store in session state
            if 'mapping_excel_data' not in st.session_state or st.session_state.get('mapping_excel_suite_id') != test_suite_id:
                try:
                    from azure_devops_client import AzureDevOpsClient
                    client = AzureDevOpsClient()
                    excel_file = client.export_to_excel(test_cases, story_id=story['key'])

                    with open(excel_file, 'rb') as f:
                        st.session_state.mapping_excel_data = f.read()
                        st.session_state.mapping_excel_suite_id = test_suite_id
                except Exception as e:
                    st.error(f"❌ Error preparing Excel: {str(e)}")

            col1, col2 = st.columns(2)

            with col1:
                # Show download button
                if st.session_state.get('mapping_excel_data'):
                    from datetime import datetime
                    st.download_button(
                        label="📥 Download Excel",
                        data=st.session_state.mapping_excel_data,
                        file_name=f"story_{story['key']}_suite_{test_suite_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        type="primary",
                        width='stretch',
                        key="mapping_excel_download_btn"
                    )

            with col2:
                if st.button("💾 Store in ChromaDB", type="secondary", width='stretch', key="store_mapping_chromadb_btn"):
                    try:
                        from chroma_storage import ChromaTestCaseStorage
                        chroma_storage = ChromaTestCaseStorage()

                        with st.spinner("Storing test cases with story mapping..."):
                            # Store with additional story metadata
                            result = chroma_storage.store_test_cases_with_story(
                                test_cases=test_cases,
                                test_plan_id=st.session_state.mapping_plan_id,
                                test_suite_id=st.session_state.mapping_suite_id,
                                story_key=story['key'],
                                story_title=story['summary']
                            )

                        # Show message based on what was stored
                        total_stored = result.get('added', 0) + result.get('updated', 0)

                        if total_stored > 0:
                            st.success(f"✅ Successfully stored! Added: {result.get('added', 0)} | Updated: {result.get('updated', 0)} | Skipped: {result.get('skipped', 0)}")
                            st.balloons()
                            # Show mapping summary
                            st.info(f"🔗 Linked to story **{story['key']}**")
                        else:
                            st.info(f"ℹ️ Not stored - All test cases already exist. Added: {result.get('added', 0)} | Updated: {result.get('updated', 0)} | Skipped: {result.get('skipped', 0)}")

                    except AttributeError:
                        # Fallback to regular storage if story mapping not implemented in chroma_storage
                        st.warning("⚠️ Story mapping storage not yet implemented in ChromaDB. Storing with regular method...")

                        result = chroma_storage.store_test_cases(test_cases, st.session_state.mapping_plan_id)

                        total_stored = result['added'] + result['updated']
                        if total_stored > 0:
                            st.success(f"✅ Successfully stored! Added: {result['added']} | Updated: {result['updated']} | Skipped: {result['skipped']}")
                            st.balloons()
                        else:
                            st.info(f"ℹ️ Not stored - All test cases already exist. Added: {result['added']} | Updated: {result['updated']} | Skipped: {result['skipped']}")

                    except Exception as e:
                        st.error(f"❌ Error storing test cases: {str(e)}")
                        import traceback
                        with st.expander("Error Details"):
                            st.code(traceback.format_exc())


def main():
    """Main application function"""
    st.title("Jira Test Case Generator")
    st.markdown("---")

    # Initialize session state
    initialize_session_state()

    # Setup Jira connection
    is_connected = setup_jira_connection()

    if not is_connected:
        st.info("Please configure Jira settings in the sidebar to get started")

        # Instructions
        st.markdown("""
        ## Getting Started

        1. **Configure Jira Connection**
           - Enter your Jira base URL (e.g., `https://your-domain.atlassian.net`)
           - Provide your email address
           - Generate and enter an API token from [Atlassian Account Settings](https://id.atlassian.com/manage-profile/security/api-tokens)

        2. **Fetch Sprint Stories**
           - Enter a Sprint ID to view all stories in that sprint
           - Use filters to narrow down the results

        3. **View Story Details**
           - Enter an issue key (e.g., PROJ-123) to view detailed information
           - See title, description, and acceptance criteria

        4. **Search by Label**
           - Enter a label name (e.g., 'Luxe') to find all stories with that label
           - Filter by issue type, status, and priority
           - Export results to CSV

        5. **Advanced Search**
           - Use JQL queries for complex searches
           - Choose from predefined templates or write custom queries

        ---

        ### Resources
        - [Jira REST API Documentation](https://developer.atlassian.com/cloud/jira/platform/rest/v3/)
        - [JQL Guide](https://www.atlassian.com/software/jira/guides/jql)
        - [Generate API Token](https://id.atlassian.com/manage-profile/security/api-tokens)
        """)
        return

    # Create tabs for different sections
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "Sprint Stories",
        "Story Details",
        "Xray Test Cases",
        "Search by Label",
        "Advanced Search"
    ])

    with tab1:
        display_sprint_section(st.session_state.jira_service)

    with tab2:
        display_issue_details_section(st.session_state.jira_service)

    with tab3:
        display_xray_test_cases_section()

    with tab4:
        display_label_search_section(st.session_state.jira_service)

    with tab5:
        display_search_section(st.session_state.jira_service)

    # Footer
    st.markdown("---")
    st.caption("Jira Test Case Generator | Powered by Streamlit")


if __name__ == "__main__":
    main()
