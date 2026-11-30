"""
ChromaDB Viewer - Separate Page
Access at: http://localhost:8501/ChromaDB_Viewer
"""
import streamlit as st
import pandas as pd
import sys
import os
import re

# Add parent directory to path to import modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

st.set_page_config(
    page_title="ChromaDB Test Cases Viewer",
    layout="wide",
    initial_sidebar_state="collapsed",
    menu_items={
        'Get Help': None,
        'Report a bug': None,
        'About': None
    }
)

# Hide all toolbar icons and table controls
st.markdown("""
<style>
    [data-testid="stToolbar"] {
        display: none;
    }
    [data-testid="StyledFullScreenButton"] {
        display: none;
    }
    button[title="View fullscreen"] {
        display: none;
    }
    button[title="Download"] {
        display: none;
    }
    button[title="Search"] {
        display: none;
    }
    .stDataFrame button {
        display: none!important;
    }
</style>
""", unsafe_allow_html=True)

st.title("ChromaDB Viewer - 3-Collection Architecture")
st.markdown("View Stories, Test Cases, and Test Steps stored in ChromaDB")

# Console log for page access
print("="*80, flush=True)
print("ChromaDB Viewer Page Opened", flush=True)
print("="*80, flush=True)

try:
    # Import without caching
    import sys
    if 'chroma_storage' in sys.modules:
        del sys.modules['chroma_storage']

    from chroma_storage import ChromaTestCaseStorage

    storage = ChromaTestCaseStorage()
    print("ChromaDB storage initialized", flush=True)

    # Get statistics with error handling
    try:
        stats = storage.get_statistics()
        print(f"Statistics: {stats['total_stories']} Stories, {stats['total_test_cases']} Test Cases, {stats['total_test_steps']} Test Steps", flush=True)
    except Exception as e:
        st.error(f"Error getting statistics: {e}")
        stats = {
            'total_stories': 0,
            'total_test_cases': 0,
            'total_test_steps': 0,
            'collection_name': 'Multi-Collection'
        }

    # Display statistics for all 3 collections
    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric("Total Stories", stats.get('total_stories', 0))

    with col2:
        st.metric("Total Test Cases", stats.get('total_test_cases', 0))

    with col3:
        st.metric("Total Test Steps", stats.get('total_test_steps', 0))

    # Add Clear ChromaDB button with modal dialog
    @st.dialog("Delete All Data from ChromaDB?")
    def confirm_delete():
        print("\nDelete All Data Dialog Opened", flush=True)
        st.write("Are you sure you want to delete all Stories, Test Cases, and Test Steps from ChromaDB?")
        st.write("**This action cannot be undone!**")

        col1, col2 = st.columns(2)

        with col1:
            if st.button("Yes, Delete All", type="primary", width='stretch'):
                print("="*80, flush=True)
                print("User Confirmed: DELETE ALL DATA", flush=True)
                print("="*80, flush=True)
                storage.clear_all_collections()
                print("All ChromaDB collections cleared successfully", flush=True)
                print("="*80, flush=True)
                st.success(f"Deleted all data from all collections!")
                st.rerun()

        with col2:
            if st.button("Cancel", type="secondary", width='stretch'):
                print("User Cancelled: Delete operation cancelled", flush=True)
                print("="*80, flush=True)
                st.rerun()

    # Show button to trigger dialog
    if st.button("Clear All ChromaDB Data", type="secondary"):
        print("\n'Clear All ChromaDB Data' button clicked", flush=True)
        confirm_delete()

    # Create tabs for 3 collections
    tab1, tab2, tab3 = st.tabs(["Stories", "Test Cases", "Test Steps"])

    # ==================== TAB 1: STORIES ====================
    with tab1:
        # Log tab access only once per session
        if 'stories_tab_logged' not in st.session_state:
            print("\nStories Tab Accessed", flush=True)
            st.session_state.stories_tab_logged = True

        # Add delete story function
        if 'delete_story_key' in st.session_state and st.session_state.delete_story_key:
            try:
                story_key = st.session_state.delete_story_key
                storage.stories.delete(ids=[story_key])
                st.success(f"Deleted story: {story_key}")
                print(f"Deleted story: {story_key}", flush=True)
                st.session_state.delete_story_key = None
                st.rerun()
            except Exception as e:
                st.error(f"Error deleting story: {e}")
                st.session_state.delete_story_key = None

        st.markdown("---")

        col1, col2 = st.columns([3, 1])
        with col1:
            st.subheader("All Stories")
        with col2:
            st.write("") # Spacing

        all_stories = storage.get_all_stories()
        print(f" Retrieved {len(all_stories)} stories from ChromaDB", flush=True)

        if len(all_stories) > 0:
            # Create DataFrame for stories
            df_stories = pd.DataFrame(all_stories)

            # Select and rename columns for display. Description and Acceptance
            # Criteria are intentionally excluded from the main table - they are
            # shown via the "View Details" expander per row instead.
            display_columns = {
                'created_at_display': 'Created Date and Time',
                'story_key': 'Story Key',
                'title': 'Title',
                'status': 'Status',
                'priority': 'Priority',
                'issue_type': 'Type',
                'test_case_count': 'Test Case Count',
                'has_test_cases': 'Has Test Cases'
            }

            # Keep only the columns we want (fall back gracefully if a column is
            # missing from older records, though all keys below are always present
            # since get_all_stories() fills them with '' defaults)
            available_cols = [c for c in display_columns.keys() if c in df_stories.columns]
            df_display = df_stories[available_cols].rename(columns=display_columns)

            # Additional cleaning for CSV export (to handle any remaining encoding issues)
            def clean_for_csv(text):
                if not isinstance(text, str):
                    return text
                # Fix common encoding issues
                replacements = {
                    'â€¢': '•', 'â€"': '—', 'â€"': '–',
                    'â€˜': ''', 'â€™': ''', 'â€œ': '"', 'â€': '"',
                    'Â': '', '\xa0': ' '
                }
                for old, new in replacements.items():
                    text = text.replace(old, new)
                return text

            # Apply cleaning to text columns for CSV
            df_csv = df_display.copy()
            for col in ['Title', 'Description', 'Acceptance Criteria']:
                if col in df_csv.columns:
                    df_csv[col] = df_csv[col].apply(clean_for_csv)

            # Download CSV button
            col1, col2 = st.columns([5, 1])
            with col2:
                # Export CSV with UTF-8 encoding and cleaned data
                csv = df_csv.to_csv(index=False, encoding='utf-8-sig')
                if st.download_button(
                    label="CSV",
                    data=csv,
                    file_name="chromadb_stories.csv",
                    mime="text/csv",
                    width='stretch'
                ):
                    print(f"CSV Download: chromadb_stories.csv ({len(all_stories)} stories)", flush=True)

            st.caption(f"Showing all {len(all_stories)} stories")

            # Display stories with individual delete buttons
            for idx, story in enumerate(all_stories):
                with st.expander(f"{story['story_key']}: {story.get('title', 'N/A')[:80]}", expanded=False):
                    col1, col2 = st.columns([4, 1])

                    with col1:
                        st.markdown(f"**Created Date and Time:** {story.get('created_at_display', 'N/A')}")
                        st.markdown(f"**Story Key:** {story['story_key']}")
                        st.markdown(f"**Title:** {story.get('title', 'N/A')}")
                        st.markdown(f"**Status:** {story.get('status', 'N/A') or 'N/A'}")
                        st.markdown(f"**Priority:** {story.get('priority', 'N/A') or 'N/A'}")
                        st.markdown(f"**Type:** {story.get('issue_type', 'N/A') or 'N/A'}")
                        st.markdown(f"**Test Case Count:** {story.get('test_case_count', 0)}")
                        st.markdown(f"**Has Test Cases:** {'Yes' if int(story.get('test_case_count', 0)) > 0 else 'No'}")

                        if story.get('description'):
                            with st.expander("Description", expanded=False):
                                st.write(story['description'])

                        if story.get('acceptance_criteria'):
                            with st.expander("Acceptance Criteria", expanded=False):
                                st.write(story['acceptance_criteria'])

                    with col2:
                        if st.button("Delete", key=f"delete_story_{idx}", type="secondary", use_container_width=True):
                            st.session_state.delete_story_key = story['story_key']
                            st.rerun()
        else:
            st.info("No stories stored in ChromaDB yet.")

    # ==================== TAB 2: TEST CASES ====================
    with tab2:
        # Log tab access only once per session
        if 'test_cases_tab_logged' not in st.session_state:
            print("\nTest Cases Tab Accessed", flush=True)
            st.session_state.test_cases_tab_logged = True

        # Add delete test case function
        if 'delete_test_key' in st.session_state and st.session_state.delete_test_key:
            try:
                test_key = st.session_state.delete_test_key
                storage.test_cases.delete(ids=[test_key])
                st.success(f"Deleted test case: {test_key}")
                print(f"Deleted test case: {test_key}", flush=True)
                st.session_state.delete_test_key = None
                st.rerun()
            except Exception as e:
                st.error(f"Error deleting test case: {e}")
                st.session_state.delete_test_key = None

        st.markdown("---")
        st.subheader("All Test Cases")

        all_test_cases = storage.get_all_test_cases_new()
        print(f" Retrieved {len(all_test_cases)} test cases from ChromaDB", flush=True)

        if len(all_test_cases) > 0:
            # Create DataFrame for test cases
            df_test_cases = pd.DataFrame(all_test_cases)

            # Resolve the single "Test Case ID" column: prefer test_case_key,
            # fall back to test_key, then id.
            def _resolve_test_case_id(row):
                return row.get('test_case_key') or row.get('test_key') or row.get('id', '')
            df_test_cases['test_case_id'] = df_test_cases.apply(_resolve_test_case_id, axis=1)

            # Search bar: filter rows whose Test Case ID or Story Key contains
            # the typed text (e.g. typing "EAG-4839" shows all its test cases).
            search_term = st.text_input(
                "Search by Test Case ID or Story Key",
                key="test_cases_search",
                placeholder="e.g. EAG-4839"
            ).strip()

            if search_term:
                mask = pd.Series(False, index=df_test_cases.index)
                mask = mask | df_test_cases['test_case_id'].astype(str).str.contains(search_term, case=False, na=False)
                if 'story_key' in df_test_cases.columns:
                    mask = mask | df_test_cases['story_key'].astype(str).str.contains(search_term, case=False, na=False)
                df_test_cases = df_test_cases[mask]

            # Table columns, same table style as the Test Steps tab: Created
            # Date and Time, Story Key, Test Case ID, Title - that's enough.
            display_cols = ['created_at_display', 'story_key', 'test_case_id', 'title']
            display_cols = [c for c in display_cols if c in df_test_cases.columns]
            df_display = df_test_cases[display_cols].copy()

            column_renames = {
                'created_at_display': 'Created Date and Time',
                'story_key': 'Story Key',
                'test_case_id': 'Test Case ID',
                'title': 'Title',
            }
            df_display = df_display.rename(columns={k: v for k, v in column_renames.items() if k in df_display.columns})

            # Additional cleaning for CSV export
            def clean_for_csv(text):
                if not isinstance(text, str):
                    return text
                replacements = {
                    'â€¢': '•', 'â€"': '—', 'â€"': '–',
                    'â€˜': ''', 'â€™': ''', 'â€œ': '"', 'â€': '"',
                    'Â': '', '\xa0': ' '
                }
                for old, new in replacements.items():
                    text = text.replace(old, new)
                return text

            # Apply cleaning to text columns
            df_csv = df_display.copy()
            if 'Title' in df_csv.columns:
                df_csv['Title'] = df_csv['Title'].apply(clean_for_csv)

            # Download CSV button
            col1, col2 = st.columns([5, 1])
            with col2:
                # Export CSV with UTF-8 encoding and cleaned data
                csv = df_csv.to_csv(index=False, encoding='utf-8-sig')
                if st.download_button(
                    label="CSV",
                    data=csv,
                    file_name="chromadb_test_cases.csv",
                    mime="text/csv",
                    width='stretch'
                ):
                    print(f"CSV Download: chromadb_test_cases.csv ({len(all_test_cases)} test cases)", flush=True)

            if search_term:
                st.caption(f"Showing {len(df_display)} of {len(all_test_cases)} test cases matching \"{search_term}\"")
            else:
                st.caption(f"Showing all {len(all_test_cases)} test cases")

            if len(df_display) > 0:
                st.dataframe(
                    df_display,
                    width='stretch',
                    height=600,
                    hide_index=True,
                    column_config={
                        "Created Date and Time": st.column_config.TextColumn("Created Date and Time", width="medium"),
                        "Story Key": st.column_config.TextColumn("Story Key", width="medium"),
                        "Test Case ID": st.column_config.TextColumn("Test Case ID", width="medium"),
                        "Title": st.column_config.TextColumn("Title", width="large"),
                    }
                )
            else:
                st.info(f"No test cases match \"{search_term}\".")
        else:
            st.info("No test cases stored in ChromaDB yet.")

    # ==================== TAB 3: TEST STEPS ====================
    with tab3:
        # Log tab access only once per session
        if 'test_steps_tab_logged' not in st.session_state:
            print("\nTest Steps Tab Accessed", flush=True)
            st.session_state.test_steps_tab_logged = True

        st.markdown("---")
        st.subheader("All Test Steps")

        all_test_steps = storage.get_all_test_steps_new()
        print(f" Retrieved {len(all_test_steps)} test steps from ChromaDB", flush=True)

        if len(all_test_steps) > 0:
            # Create DataFrame for test steps
            df_test_steps = pd.DataFrame(all_test_steps)

            # Search bar: filter rows whose Test Key or Story Key contains the
            # typed text (e.g. typing "EAG-4839" shows all test cases/steps for
            # that story).
            search_term = st.text_input(
                "Search by Test Key or Story Key",
                key="test_steps_search",
                placeholder="e.g. EAG-4839"
            ).strip()

            if search_term:
                mask = pd.Series(False, index=df_test_steps.index)
                if 'test_case_key' in df_test_steps.columns:
                    mask = mask | df_test_steps['test_case_key'].astype(str).str.contains(search_term, case=False, na=False)
                if 'story_key' in df_test_steps.columns:
                    mask = mask | df_test_steps['story_key'].astype(str).str.contains(search_term, case=False, na=False)
                df_test_steps = df_test_steps[mask]

            # Select columns to display
            display_cols = []
            if 'created_at_display' in df_test_steps.columns:
                display_cols.append('created_at_display')
            if 'test_case_key' in df_test_steps.columns:
                display_cols.append('test_case_key')
            if 'story_key' in df_test_steps.columns:
                display_cols.append('story_key')
            if 'step_number' in df_test_steps.columns:
                display_cols.append('step_number')
            if 'action' in df_test_steps.columns:
                display_cols.append('action')
            if 'data' in df_test_steps.columns:
                display_cols.append('data')
            if 'expected_result' in df_test_steps.columns:
                display_cols.append('expected_result')

            # Filter to show only available columns. Rows are already ordered by
            # get_all_test_steps_new() as: newest test case first, then step
            # number ascending within each test case.
            df_display = df_test_steps[display_cols].copy()

            # Additional cleaning for CSV export
            def clean_for_csv(text):
                if not isinstance(text, str):
                    return text
                replacements = {
                    'â€¢': '•', 'â€"': '—', 'â€"': '–',
                    'â€˜': ''', 'â€™': ''', 'â€œ': '"', 'â€': '"',
                    'Â': '', '\xa0': ' '
                }
                for old, new in replacements.items():
                    text = text.replace(old, new)
                return text

            # Apply cleaning to text columns
            df_csv = df_display.copy()
            if 'action' in df_csv.columns:
                df_csv['action'] = df_csv['action'].apply(clean_for_csv)
            if 'data' in df_csv.columns:
                df_csv['data'] = df_csv['data'].apply(clean_for_csv)
            if 'expected_result' in df_csv.columns:
                df_csv['expected_result'] = df_csv['expected_result'].apply(clean_for_csv)

            # Download CSV button
            col1, col2 = st.columns([5, 1])
            with col2:
                # Export CSV with UTF-8 encoding and cleaned data
                csv = df_csv.to_csv(index=False, encoding='utf-8-sig')
                if st.download_button(
                    label="CSV",
                    data=csv,
                    file_name="chromadb_test_steps.csv",
                    mime="text/csv",
                    width='stretch'
                ):
                    print(f"CSV Download: chromadb_test_steps.csv ({len(all_test_steps)} test steps)", flush=True)

            if search_term:
                st.caption(f"Showing {len(df_display)} of {len(all_test_steps)} test steps matching \"{search_term}\"")
            else:
                st.caption(f"Showing all {len(all_test_steps)} test steps")

            if len(df_display) > 0:
                # Display test steps table
                st.dataframe(
                    df_display,
                    width='stretch',
                    height=600,
                    hide_index=True,
                    column_config={
                        "created_at_display": st.column_config.TextColumn("Created Date and Time", width="medium"),
                        "test_case_key": st.column_config.TextColumn("Test Key", width="medium"),
                        "story_key": st.column_config.TextColumn("Story Key", width="medium"),
                        "step_number": st.column_config.NumberColumn("Step #", width="small"),
                        "action": st.column_config.TextColumn("Action", width="large"),
                        "data": st.column_config.TextColumn("Data", width="medium"),
                        "expected_result": st.column_config.TextColumn("Expected Result", width="large")
                    }
                )
            else:
                st.info(f"No test steps match \"{search_term}\".")
        else:
            st.info("No test steps stored in ChromaDB yet.")

except Exception as e:
    st.error(f"Error accessing ChromaDB: {str(e)}")
    import traceback
    with st.expander("Error Details"):
        st.code(traceback.format_exc())
