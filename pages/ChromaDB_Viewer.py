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
        display: none !important;
    }
</style>
""", unsafe_allow_html=True)

st.title("📊 ChromaDB Test Cases Viewer")
st.markdown("View test cases stored in ChromaDB in table format")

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

    # Add Clear ChromaDB button with modal dialog
    @st.dialog("⚠️ Delete All Test Cases?")
    def confirm_delete():
        st.write("Are you sure you want to delete all test cases from ChromaDB?")
        st.write("**This action cannot be undone!**")

        col1, col2 = st.columns(2)

        with col1:
            if st.button("✅ Yes, Delete All", type="primary", use_container_width=True):
                all_ids = storage.collection.get()['ids']
                if all_ids:
                    storage.collection.delete(ids=all_ids)
                    st.success(f"✅ Deleted {len(all_ids)} test cases!")
                    st.rerun()
                else:
                    st.info("ChromaDB is already empty")

        with col2:
            if st.button("❌ Cancel", type="secondary", use_container_width=True):
                st.rerun()

    # Show button to trigger dialog
    if st.button("🗑️ Clear All ChromaDB Data", type="secondary"):
        confirm_delete()
    
    st.markdown("---")

    # Get all test cases
    if stats['total_test_cases'] > 0:
        all_cases = storage.collection.get(include=['documents', 'metadatas'])

        # Parse documents to extract step-by-step data
        all_table_rows = []
        rec_id = 1

        for idx, case_id in enumerate(all_cases['ids']):
            metadata = all_cases['metadatas'][idx]
            document = all_cases['documents'][idx]

            tc_id = metadata.get('test_case_id', 'N/A')
            title = metadata.get('title', 'N/A')

            # Parse the document to extract steps - exact format from ChromaDB
            # Format: Step #: X\nAction: YYY\nExpected Result: ZZZ\n\n
            lines = document.split('\n')

            current_step = None
            current_action = None
            current_expected = None

            for line in lines:
                if line.startswith('Step #:'):
                    # Save previous step if exists
                    if current_step is not None:
                        all_table_rows.append({
                            'RecID': rec_id,
                            'Test Case ID': tc_id,
                            'Title': title,
                            'Step #': current_step,
                            'Action': current_action,
                            'Expected Result': current_expected
                        })
                        rec_id += 1

                    # Start new step
                    current_step = line.replace('Step #:', '').strip()
                    current_action = ''
                    current_expected = ''

                elif line.startswith('Action:'):
                    current_action = line.replace('Action:', '').strip()

                elif line.startswith('Expected Result:'):
                    current_expected = line.replace('Expected Result:', '').strip()

            # Add last step
            if current_step is not None:
                all_table_rows.append({
                    'RecID': rec_id,
                    'Test Case ID': tc_id,
                    'Title': title,
                    'Step #': current_step,
                    'Action': current_action,
                    'Expected Result': current_expected
                })
                rec_id += 1

        # Create DataFrame
        df_full = pd.DataFrame(all_table_rows)

        st.markdown("---")
        st.subheader("📋 All Test Cases - SQL Table Format")

        # Search and Download in same row at top-right
        col1, col2, col3 = st.columns([2, 2, 1])

        with col1:
            # Initialize search term in session state if not exists
            if 'search_term' not in st.session_state:
                st.session_state.search_term = ""

            search_term = st.text_input(
                "Search",
                value=st.session_state.search_term,
                placeholder="Search by Test Case ID or Title...",
                key="search_input",
                label_visibility="collapsed"
            )

            # Update session state
            st.session_state.search_term = search_term

        with col2:
            st.write("")  # Spacer

        with col3:
            csv = df_full.to_csv(index=False)
            st.download_button(
                label="📥 CSV",
                data=csv,
                file_name="chromadb_test_cases.csv",
                mime="text/csv",
                use_container_width=True
            )

        # Filter dataframe based on search (auto-updates as you type)
        if search_term:
            mask = (
                df_full['Test Case ID'].astype(str).str.contains(search_term, case=False, na=False) |
                df_full['Title'].astype(str).str.contains(search_term, case=False, na=False)
            )
            df_display = df_full[mask]
            st.caption(f"Showing {len(df_display)} of {len(df_full)} records")
        else:
            df_display = df_full
            st.caption(f"Showing all {len(df_full)} records")

        # Display table
        st.dataframe(
            df_display,
            use_container_width=True,
            height=600,
            hide_index=True,
            column_config={
                "RecID": st.column_config.NumberColumn(
                    "RecID",
                    help="Record ID",
                    width="small"
                ),
                "Test Case ID": st.column_config.TextColumn(
                    "Test Case ID",
                    width="medium"
                ),
                "Title": st.column_config.TextColumn(
                    "Title",
                    width="large"
                ),
                "Step #": st.column_config.TextColumn(
                    "Step #",
                    width="small"
                ),
                "Action": st.column_config.TextColumn(
                    "Action",
                    width="large"
                ),
                "Expected Result": st.column_config.TextColumn(
                    "Expected Result",
                    width="large"
                )
            }
        )



    else:
        st.info("No test cases stored in ChromaDB yet. Go to 'Azure DevOps Test Cases' tab to fetch and store test cases.")

except Exception as e:
    st.error(f"Error accessing ChromaDB: {str(e)}")
    import traceback
    with st.expander("Error Details"):
        st.code(traceback.format_exc())
