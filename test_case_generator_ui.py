"""
New Test Case Generator UI (wizard-style: Select Project -> Select Feature ->
Select Story -> Generate & Review), built to match the Figma mockups.

NOTE: This screen currently uses static mock data only. Backend wiring
(Jira + ChromaDB) will be connected in a later pass.
"""
import time
import streamlit as st
from config import Config
from wizard_mock_data import (
    MOCK_FEATURES, MOCK_STORIES,
    MOCK_GENERATED_TESTS, MOCK_GENERATION_STEPS, MOCK_EXISTING_TESTS
)


STEPS = ["Select project", "Select feature", "Select story", "Generate & review"]


def _get_projects():
    """Returns the list of projects to show in the project-level section.

    Fetches all projects the authenticated Jira user has access to
    (cached in session state). No project-key allowlist is applied -
    whatever the connected Jira account can see shows up here.
    Falls back to an empty list if Jira isn't connected.
    """
    if 'wiz_live_projects' not in st.session_state:
        st.session_state.wiz_live_projects = None

    if st.session_state.wiz_live_projects is None:
        jira_service = st.session_state.get('jira_service')
        fetched = []
        if jira_service is not None:
            try:
                raw_projects = jira_service.get_all_projects()
                for rp in raw_projects:
                    key = rp.get('key', '')
                    name = rp.get('name', '')
                    base = MOCK_FEATURES.get(key) or MOCK_FEATURES.get('AC') or []
                    if key not in MOCK_FEATURES:
                        MOCK_FEATURES[key] = base
                    fetched.append({
                        "key": key,
                        "name": name,
                        "desc": rp.get('projectTypeKey', 'Jira project'),
                        "features": len(base),
                        "stories": sum(f.get('stories', 0) for f in base),
                        "updated": "Synced from Jira",
                    })
            except Exception:
                fetched = []
        st.session_state.wiz_live_projects = fetched

    return st.session_state.wiz_live_projects or []


def _epic_to_feature_dict(epic_meta):
    """Convert a ChromaDB epic metadata dict into the feature dict shape the UI expects."""
    story_count = int(epic_meta.get("story_count", "0") or 0)
    return {
        "key": epic_meta.get("epic_key", ""),
        "name": epic_meta.get("epic_name", ""),
        "desc": epic_meta.get("description", "") or "No description",
        "stories": story_count,
        "coverage": 0.0,
        "status": epic_meta.get("status", "To Do"),
    }


def _get_features_for_project(project_key):
    """Returns the list of features (epics) to show for the selected project.

    First checks ChromaDB for epics already tagged with this project key
    (stored there on a previous visit). If none are found, fetches epics
    live from Jira, stores them in ChromaDB tagged with the project key,
    then returns them. Cached per-project in session state to avoid
    redundant Jira/ChromaDB calls within the same session.
    """
    if 'wiz_features_by_project' not in st.session_state:
        st.session_state.wiz_features_by_project = {}

    cache = st.session_state.wiz_features_by_project
    if project_key in cache:
        return cache[project_key]

    features = []
    try:
        from chroma_storage import ChromaTestCaseStorage
        chroma = ChromaTestCaseStorage()

        stored_epics = chroma.get_epics_by_project(project_key)
        if stored_epics:
            features = [_epic_to_feature_dict(e) for e in stored_epics]
        else:
            jira_service = st.session_state.get('jira_service')
            if jira_service is not None:
                raw_epics = jira_service.get_epics_for_project(project_key)
                for epic in raw_epics:
                    epic_key = epic.get('key', '')
                    fields = epic.get('fields', {}) or {}
                    epic_name = fields.get('summary', epic_key)
                    description = fields.get('description', '') or ''
                    if isinstance(description, dict):
                        # Jira may return description as Atlassian Document Format
                        description = ''
                    status = (fields.get('status') or {}).get('name', 'To Do')

                    chroma.store_epic(
                        epic_key=epic_key,
                        epic_name=epic_name,
                        description=description,
                        status=status,
                        project_key=project_key,
                    )
                    features.append({
                        "key": epic_key,
                        "name": epic_name,
                        "desc": description or "No description",
                        "stories": 0,
                        "coverage": 0.0,
                        "status": status,
                    })
    except Exception:
        features = MOCK_FEATURES.get(project_key, [])

    cache[project_key] = features
    return features


def _story_meta_to_ui_dict(story_meta, chroma=None):
    """Convert a ChromaDB story metadata dict into the shape the Select Story UI expects."""
    story_key = story_meta.get("story_key", "")
    test_count = int(story_meta.get("test_case_count", "0") or 0)
    if chroma is not None and story_key:
        try:
            test_count = len(chroma.get_test_cases_by_story(story_key))
        except Exception:
            pass
    ac_text = story_meta.get("acceptance_criteria", "") or ""
    ac_list = [line.strip("-• ").strip() for line in ac_text.split("\n") if line.strip()] or (
        [ac_text] if ac_text else []
    )
    return {
        "id": story_meta.get("story_key", ""),
        "title": story_meta.get("title", ""),
        "status": story_meta.get("status", "To do"),
        "in_db": True,
        "tests": test_count,
        "ac": ac_list,
        "description": story_meta.get("description", ""),
        "priority": story_meta.get("priority", ""),
        "assignee": story_meta.get("assignee", ""),
        "issue_type": story_meta.get("issue_type", ""),
        "labels": story_meta.get("labels", ""),
    }


AC_CUSTOM_FIELDS = [
    'customfield_10091', 'customfield_10092', 'customfield_10093',
    'customfield_10050', 'Acceptance Criteria', 'acceptance_criteria'
]


def _extract_acceptance_criteria_field(jira_service, fields):
    """Look for acceptance criteria in known Jira custom fields (used by epic/story
    import elsewhere in this app). Returns '' if none of the known fields have content."""
    for field_id in AC_CUSTOM_FIELDS:
        value = fields.get(field_id)
        if not value:
            continue
        if isinstance(value, dict):
            parsed = jira_service._extract_text_from_adf(value)
            if parsed and len(parsed.strip()) > 5:
                return parsed
        elif isinstance(value, str) and len(value.strip()) > 5:
            return value
    return ""


def _split_description_and_ac(full_text):
    """Split a Jira description's extracted text into (description, acceptance_criteria).

    Jira stories commonly embed an "Acceptance Criteria" heading (and sometimes
    "Out of Scope" / "Reason for Block" headings after it) inside the single
    description field rather than a separate field. This looks for those
    section headings (line-by-line) and buckets content accordingly.
    """
    if not full_text:
        return "", ""

    AC_HEADINGS = {"acceptance criteria", "acceptance criteria:"}
    END_HEADINGS = {"out of scope", "out of scope:", "reason for block", "reason for block:"}

    desc_lines, ac_lines = [], []
    section = "description"
    for line in full_text.split("\n"):
        stripped = line.strip()
        lower = stripped.lower()
        if lower in AC_HEADINGS:
            section = "ac"
            continue
        if lower in END_HEADINGS and section == "ac":
            section = "done"
            continue
        if section == "description":
            desc_lines.append(line)
        elif section == "ac":
            ac_lines.append(line)

    description = "\n".join(l for l in desc_lines if l.strip()).strip()
    acceptance_criteria = "\n".join(l for l in ac_lines if l.strip()).strip()
    return description, acceptance_criteria


def _get_stories_for_feature(project_key, feature_key):
    """Returns the list of user stories to show for the selected feature (epic).

    Checks ChromaDB first for stories already tagged with this epic_key
    (stored there on a previous visit). If none are found, fetches stories
    live from Jira under that epic, stores them in ChromaDB tagged with the
    epic_key, then returns them. Cached per-feature in session state to
    avoid redundant Jira/ChromaDB calls within the same session.
    """
    if 'wiz_stories_by_feature' not in st.session_state:
        st.session_state.wiz_stories_by_feature = {}

    cache = st.session_state.wiz_stories_by_feature
    if feature_key in cache:
        return cache[feature_key]

    stories = []
    try:
        from chroma_storage import ChromaTestCaseStorage
        chroma = ChromaTestCaseStorage()

        stored_stories = chroma.get_stories_by_epic(feature_key)
        # Treat cache as stale if any story is missing a real status (older
        # cache entries predate capturing status/priority/assignee from Jira) -
        # fall through to a live re-fetch instead of showing an incorrect default.
        cache_is_complete = stored_stories and all(s.get('status') for s in stored_stories)
        if cache_is_complete:
            stories = [_story_meta_to_ui_dict(s, chroma=chroma) for s in stored_stories]
        else:
            jira_service = st.session_state.get('jira_service')
            if jira_service is not None:
                raw_stories = jira_service.get_stories_in_epic(feature_key)
                for issue in raw_stories:
                    story_key = issue.get('key', '')
                    fields = issue.get('fields', {}) or {}
                    summary = fields.get('summary', story_key)
                    raw_description = jira_service._extract_text_from_adf(fields.get('description', ''))
                    description, acceptance_criteria = _split_description_and_ac(raw_description)
                    if not acceptance_criteria:
                        acceptance_criteria = _extract_acceptance_criteria_field(jira_service, fields)
                    status = (fields.get('status') or {}).get('name', 'To do')
                    priority = (fields.get('priority') or {}).get('name', '')
                    assignee = (fields.get('assignee') or {}).get('displayName', 'Unassigned')
                    issue_type = (fields.get('issuetype') or {}).get('name', '')
                    labels = ", ".join(fields.get('labels') or [])

                    chroma.store_story_with_epic(
                        epic_key=feature_key,
                        story_key=story_key,
                        summary=summary,
                        description=description,
                        acceptance_criteria=acceptance_criteria,
                        update_existing=True,
                        status=status,
                        project_key=project_key,
                        priority=priority,
                        assignee=assignee,
                        issue_type=issue_type,
                        labels=labels,
                    )
                    ac_list = [l.strip("-\u2022 ").strip() for l in acceptance_criteria.split("\n") if l.strip()]
                    try:
                        linked_tests = len(chroma.get_test_cases_by_story(story_key))
                    except Exception:
                        linked_tests = 0
                    stories.append({
                        "id": story_key,
                        "title": summary,
                        "status": status,
                        "in_db": True,
                        "tests": linked_tests,
                        "ac": ac_list,
                        "description": description,
                        "priority": priority,
                        "assignee": assignee,
                        "issue_type": issue_type,
                        "labels": labels,
                    })
    except Exception:
        stories = MOCK_STORIES.get(feature_key, [])

    cache[feature_key] = stories
    return stories


def _inject_css():
    st.markdown("""
    <style>
    [data-testid="stSidebar"] { background:#ffffff; border-right:1px solid #e2e8f0; }
    [data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap:0 !important; }
    [data-testid="stSidebar"] .stButton { margin:0 !important; padding:0 !important; }
    [data-testid="stSidebar"] .stButton > button {
        display:flex !important; justify-content:flex-start !important; text-align:left !important;
        border:none !important; background:transparent !important; color:#334155 !important;
        font-size:13px !important; font-weight:400 !important; padding:7px 10px !important;
        margin:0 !important; box-shadow:none !important; border-radius:8px !important;
        min-height:0 !important; line-height:1.4 !important; width:100%;
    }
    [data-testid="stSidebar"] .stButton > button div,
    [data-testid="stSidebar"] .stButton > button p,
    [data-testid="stSidebar"] .stButton > button span {
        text-align:left !important; justify-content:flex-start !important; width:100%;
        font-size:13px !important;
    }
    [data-testid="stSidebar"] .stButton > button[kind="primary"] { background:#eaf1ff !important; color:#2f6fed !important; font-weight:600 !important; }
    [data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover { background:#f1f5f9 !important; color:#334155 !important; }
    [data-testid="stSidebar"] .stButton > button:disabled { color:#94a3b8 !important; }
    .wiz-topbar { display:flex; justify-content:space-between; align-items:center; padding:6px 0 18px 0; border-bottom:1px solid #e2e8f0; margin-bottom:22px; }
    .wiz-breadcrumb { color:#475569; font-size:13px; }
    .wiz-breadcrumb b { color:#0f172a; }
    .wiz-topright { display:flex; gap:14px; align-items:center; color:#475569; font-size:13px; }
    .wiz-jira-pill { color:#16a34a; font-weight:600; }
    .wiz-avatar { width:26px; height:26px; border-radius:50%; background:#2f6fed; color:#fff; display:inline-flex; align-items:center; justify-content:center; font-size:11px; font-weight:700; }
    .wiz-side-logo { display:flex; align-items:center; gap:8px; font-weight:700; color:#0f172a; font-size:15px; margin-bottom:4px; }
    .wiz-side-team { color:#64748b; font-size:12px; margin-bottom:18px; }
    .wiz-side-heading { color:#94a3b8; font-size:11px; letter-spacing:0.06em; text-transform:uppercase; margin:14px 0 10px 2px !important; display:block; }
    .wiz-navitem { padding:7px 10px; border-radius:8px; font-size:13px; color:#334155; margin-bottom:2px; }
    .wiz-navitem.active { background:#eaf1ff; color:#2f6fed; font-weight:600; }
    .wiz-side-footer { color:#64748b; font-size:12px; margin-top:24px; }
    [data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding-bottom:64px; box-sizing:border-box; }
    .wiz-user-card {
        display:flex; align-items:center; gap:10px; padding:10px 1.5rem;
        border-top:1px solid #e2e8f0; background:#ffffff;
        position:fixed; bottom:0; left:0; width:21rem; box-sizing:border-box; z-index:999;
    }
    .wiz-user-name { font-size:13px; font-weight:600; color:#0f172a; word-break:break-all; }
    .wiz-user-role { font-size:11px; color:#64748b; }
    .wiz-kicker { color:#2f6fed; font-weight:600; font-size:12px; letter-spacing:0.06em; text-transform:uppercase; margin-bottom:4px; }
    .wiz-title { font-size:28px; font-weight:700; color:#0f172a; margin:0 0 4px 0; }
    .wiz-subtitle { color:#64748b; font-size:14px; margin-bottom:18px; }
    .wiz-stepper { display:flex; gap:28px; align-items:center; padding:14px 18px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; margin-bottom:22px; }
    .wiz-step { display:flex; align-items:center; gap:8px; font-size:13px; color:#94a3b8; }
    .wiz-step.done { color:#16a34a; font-weight:600; }
    .wiz-step.active { color:#2f6fed; font-weight:700; }
    .wiz-dot { width:20px; height:20px; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; font-size:11px; border:2px solid #cbd5e1; color:#94a3b8; }
    .wiz-step.done .wiz-dot { background:#16a34a; border-color:#16a34a; color:#fff; }
    .wiz-step.active .wiz-dot { background:#2f6fed; border-color:#2f6fed; color:#fff; }
    .wiz-badge { display:inline-block; padding:2px 10px; border-radius:999px; font-size:12px; font-weight:600; }
    .badge-green { background:#dcfce7; color:#15803d; }
    .badge-blue { background:#dbeafe; color:#1d4ed8; }
    .badge-grey { background:#f1f5f9; color:#475569; }
    .wiz-card-title { font-weight:700; font-size:14px; color:#0f172a; }
    .wiz-card-sub { color:#64748b; font-size:12px; margin-bottom:6px; }
    .wiz-meta { color:#64748b; font-size:12px; }
    .wiz-section-heading { color:#0f172a; font-weight:600; font-size:12px; letter-spacing:0.02em; margin-bottom:4px; }
    .wiz-meta-label { color:#0f172a; font-weight:600; }
    .wiz-meta-dark { color:#0f172a; font-weight:600; font-size:12px; }
    div[class*="st-key-wiz_story_row_"] .stButton > button,
    div[class*="st-key-wiz_story_row_"] button {
        display:flex !important; justify-content:flex-start !important; text-align:left !important;
    }
    div[class*="st-key-wiz_story_row_"] button div,
    div[class*="st-key-wiz_story_row_"] button p,
    div[class*="st-key-wiz_story_row_"] button span {
        text-align:left !important; justify-content:flex-start !important; width:100%;
    }
    .wiz-divider { border-top:1px solid #e2e8f0; margin:14px 0; }
    .wiz-selected-bar { background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:12px 16px; margin-bottom:18px; display:flex; justify-content:space-between; align-items:center; }
    .wiz-bottom-bar { display:flex; justify-content:space-between; align-items:center; margin-top:18px; padding-top:14px; border-top:1px solid #e2e8f0; }
    .wiz-dialog-card { background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:10px 14px; margin:10px 0; }
    .wiz-dialog-breadcrumb { color:#64748b; font-size:12px; }
    .wiz-dialog-note { color:#dc2626; font-size:12px; margin-top:8px; }
    .wiz-success-banner { background:#f0fdf4; border:1px solid #bbf7d0; border-radius:10px; padding:12px 16px; margin-bottom:14px; color:#166534; font-size:13px; }
    .wiz-stat-row { color:#475569; font-size:13px; margin-bottom:14px; }
    .wiz-gen-pct { font-size:34px; font-weight:700; color:#2f6fed; text-align:right; }
    .wiz-gen-step { display:flex; justify-content:space-between; align-items:center; padding:9px 0; border-bottom:1px solid #f1f5f9; font-size:13px; }
    .wiz-gen-step-name { font-weight:600; color:#0f172a; }
    .wiz-gen-step-detail { color:#64748b; font-size:12px; }
    .wiz-gen-icon { width:18px; height:18px; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; font-size:10px; margin-right:8px; }
    .icon-done { background:#16a34a; color:#fff; }
    .icon-active { background:#2f6fed; color:#fff; }
    .icon-pending { background:#e2e8f0; color:#94a3b8; }
    .wiz-side-card { border:1px solid #e2e8f0; border-radius:10px; padding:12px 14px; margin-bottom:14px; }
    .wiz-activity-line { font-size:12px; color:#334155; padding:4px 0; border-bottom:1px solid #f1f5f9; }
    .wiz-activity-time { color:#94a3b8; margin-right:6px; }
    .priority-chip { padding:2px 10px; border-radius:999px; font-size:11px; font-weight:600; }
    .priority-High { background:#fee2e2; color:#b91c1c; }
    .priority-Medium { background:#fef3c7; color:#b45309; }
    .priority-Low { background:#f1f5f9; color:#475569; }
    .type-chip { padding:2px 10px; border-radius:999px; font-size:11px; font-weight:600; background:#eaf1ff; color:#1d4ed8; }
    </style>
    """, unsafe_allow_html=True)


def _render_stepper(current_index: int):
    parts = []
    for i, label in enumerate(STEPS):
        if i < current_index:
            cls, dot = "done", "&#10003;"
        elif i == current_index:
            cls, dot = "active", str(i + 1)
        else:
            cls, dot = "", str(i + 1)
        parts.append(f'<div class="wiz-step {cls}"><span class="wiz-dot">{dot}</span>{label}</div>')
    st.markdown(f'<div class="wiz-stepper">{"".join(parts)}</div>', unsafe_allow_html=True)


def _status_badge(status: str) -> str:
    mapping = {"Done": "badge-green", "In progress": "badge-blue", "To do": "badge-grey"}
    cls = mapping.get(status, "badge-grey")
    return f'<span class="wiz-badge {cls}">{status}</span>'


def _render_sidebar():
    current_view = st.session_state.get('wiz_view', 'wizard')
    with st.sidebar:
        st.markdown(
            '<div class="wiz-side-logo">AI Test Case Generator</div>'
            '<div class="wiz-side-team">Atlas team &middot; Engineering workspace</div>',
            unsafe_allow_html=True
        )
        st.markdown('<div class="wiz-side-heading">Workspace</div>', unsafe_allow_html=True)
        if st.button("Overview", key="nav_overview", use_container_width=True,
                     type="primary" if current_view == 'overview' else "secondary"):
            st.session_state.wiz_view = 'overview'
            st.rerun()
        if st.button("Test case generator", key="nav_test_case_generator", use_container_width=True,
                     type="primary" if current_view == 'wizard' else "secondary"):
            st.session_state.wiz_view = 'wizard'
            st.rerun()
        if st.button("Test case library", key="nav_test_case_library", use_container_width=True,
                     type="primary" if current_view == 'library' else "secondary"):
            if not st.session_state.get('wiz_story'):
                st.session_state.wiz_view = 'wizard'
                st.session_state.wiz_step = 0
            else:
                st.session_state.wiz_view = 'library'
            st.rerun()
        if st.button("Generation history", key="nav_generation_history", use_container_width=True,
                     type="primary" if current_view == 'history' else "secondary"):
            st.session_state.wiz_view = 'history'
            st.rerun()
        st.markdown(
            '<div class="wiz-side-footer">All systems operational<br>Jira and database connected</div>',
            unsafe_allow_html=True
        )

        from config import Config
        user_email = Config.JIRA_EMAIL or "Not configured"
        initials = "".join(part[0] for part in user_email.split("@")[0].replace(".", " ").split()[:2]).upper() or "?"
        st.markdown(
            f'<div class="wiz-user-card">'
            f'<span class="wiz-avatar">{initials}</span>'
            f'<div><div class="wiz-user-name">{user_email}</div>'
            f'<div class="wiz-user-role">Jira account</div></div>'
            f'</div>',
            unsafe_allow_html=True
        )


def _render_topbar(is_connected: bool):
    view = st.session_state.get('wiz_view', 'wizard')
    crumb_map = {
        'library': "Test case library",
        'overview': "Overview",
        'history': "Generation history",
    }
    crumb_label = crumb_map.get(view, "Test case generator")
    jira_status = '<span class="wiz-jira-pill">Jira connected</span>' if is_connected else '<span style="color:#dc2626;font-weight:600;">Jira disconnected</span>'
    st.markdown(
        f'<div class="wiz-topbar">'
        f'<div class="wiz-breadcrumb">Workspace &nbsp;/&nbsp; <b>{crumb_label}</b></div>'
        f'<div class="wiz-topright">{jira_status}<span class="wiz-avatar">JD</span></div>'
        f'</div>',
        unsafe_allow_html=True
    )


def render_app_shell(is_connected: bool = True):
    """Renders the full page shell (sidebar + top bar) and the active wizard step.
    This replaces the old tab-based UI as the single entry point for the app.
    """
    _inject_css()
    _render_sidebar()
    _render_topbar(is_connected)

    if not is_connected:
        st.error(
            "Could not connect to Jira. Please check the Jira URL, email, and API "
            "token configured in the environment/.env file."
        )
        return

    display_test_case_generator_wizard()


def display_test_case_generator_wizard():
    """Entry point: renders whichever step of the wizard is currently active."""

    if 'wiz_step' not in st.session_state:
        st.session_state.wiz_step = 0
    if 'wiz_project' not in st.session_state:
        st.session_state.wiz_project = None
    if 'wiz_feature' not in st.session_state:
        st.session_state.wiz_feature = None
    if 'wiz_story' not in st.session_state:
        st.session_state.wiz_story = None

    if 'wiz_dialog' not in st.session_state:
        st.session_state.wiz_dialog = None
    if 'wiz_substep' not in st.session_state:
        st.session_state.wiz_substep = 'generating'
    if 'wiz_view' not in st.session_state:
        st.session_state.wiz_view = 'wizard'

    if st.session_state.wiz_view == 'library':
        _render_test_case_library()
    elif st.session_state.wiz_view == 'overview':
        _render_overview()
    elif st.session_state.wiz_view == 'history':
        _render_generation_history()
    else:
        step = st.session_state.wiz_step
        if step == 0:
            _render_select_project()
        elif step == 1:
            _render_select_feature()
        elif step == 2:
            _render_select_story()
        else:
            if st.session_state.wiz_substep == 'generating':
                _render_generation_progress()
            else:
                _render_review_test_cases()


def _render_overview():
    st.markdown('<div class="wiz-kicker">Workspace</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Overview</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-subtitle">A snapshot of your projects, coverage, and recent activity.</div>', unsafe_allow_html=True)

    cols = st.columns(3)
    stats = [
        ("Projects", str(len(_get_projects()))),
        ("Test cases in library", str(sum(len(v) for v in MOCK_EXISTING_TESTS.values()))),
        ("Stories tracked", str(sum(p['stories'] for p in _get_projects()))),
    ]
    for col, (label, value) in zip(cols, stats):
        with col:
            with st.container(border=True):
                st.caption(label)
                st.markdown(f'<div class="wiz-title" style="font-size:24px;">{value}</div>', unsafe_allow_html=True)

    st.markdown('<div class="wiz-divider"></div>', unsafe_allow_html=True)
    if st.button("Go to test case generator", type="primary", key="overview_go_wizard"):
        st.session_state.wiz_view = 'wizard'
        st.rerun()


def _render_generation_history():
    st.markdown('<div class="wiz-kicker">Workspace</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Generation history</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-subtitle">Recent test case generation runs across your projects.</div>', unsafe_allow_html=True)

    rows = [
        ("AC-141", "Pay with a saved card", "Jamie Davis", "Oct 27, 2026", "Approved - Version 2"),
        ("AC-144", "View tax and order total", "Jamie Davis", "Oct 24, 2026", "Approved - Version 1"),
        ("AC-145", "Receive order confirmation", "Priya Shah", "Oct 20, 2026", "In review"),
    ]
    for story_id, title, author, date, status in rows:
        with st.container(border=True):
            c1, c2, c3 = st.columns([3, 1.5, 1.5])
            with c1:
                st.markdown(
                    f'<div class="wiz-card-title">{story_id} &middot; {title}</div>'
                    f'<div class="wiz-meta">Generated by {author}</div>',
                    unsafe_allow_html=True
                )
            with c2:
                st.markdown(f'<div class="wiz-meta">{date}</div>', unsafe_allow_html=True)
            with c3:
                st.markdown(f'<span class="wiz-badge badge-grey">{status}</span>', unsafe_allow_html=True)

    st.markdown('<div class="wiz-divider"></div>', unsafe_allow_html=True)
    if st.button("Back to test case generator", key="history_back_to_wizard"):
        st.session_state.wiz_view = 'wizard'
        st.rerun()

    if st.session_state.wiz_dialog == 'fetch_from_jira':
        _dialog_fetch_from_jira()
    elif st.session_state.wiz_dialog == 'story_available':
        _dialog_story_available()
    elif st.session_state.wiz_dialog == 'tests_exist':
        _dialog_tests_exist()


def _render_select_project():
    st.markdown('<div class="wiz-kicker">AI-powered quality assurance</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Better test coverage starts here.</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-subtitle">Turn user stories into structured, review-ready test cases. Start by selecting a project.</div>', unsafe_allow_html=True)
    _render_stepper(0)

    search_col, refresh_col = st.columns([3, 2])
    with search_col:
        query = st.text_input("Search projects", placeholder="Search projects by name or key...",
                               label_visibility="collapsed", key="wiz_project_search")
    with refresh_col:
        if st.button("Re-fetch from Jira", use_container_width=True, key="wiz_refresh_projects"):
            st.session_state.wiz_live_projects = None
            st.rerun()

    all_projects = _get_projects()
    st.markdown(f"**Select a project** &nbsp; `{len(all_projects)}`")

    projects = [p for p in all_projects if query.lower() in p['name'].lower() or query.lower() in p['key'].lower()] if query else all_projects

    cols = st.columns(3)
    for i, proj in enumerate(projects):
        with cols[i % 3]:
            with st.container(border=True):
                selected = st.session_state.wiz_project == proj['key']
                title = f"{proj['name']}" + ("  ✓" if selected else "")
                st.markdown(f'<div class="wiz-card-title">{title}</div>', unsafe_allow_html=True)
                st.markdown(f'<div class="wiz-card-sub">Jira project &middot; {proj["key"]}</div>', unsafe_allow_html=True)
                st.markdown(
                    f'<div class="wiz-meta" style="display:flex;justify-content:space-between;margin-top:6px;">'
                    f'<span>{proj["updated"]}</span><span style="color:#16a34a;font-weight:600;">Synced</span></div>',
                    unsafe_allow_html=True
                )
                if st.button("Select" if not selected else "Selected", key=f"wiz_proj_{proj['key']}",
                             type="primary" if selected else "secondary", use_container_width=True):
                    st.session_state.wiz_project = proj['key']
                    st.rerun()

    st.markdown('<div class="wiz-bottom-bar">', unsafe_allow_html=True)
    left, right = st.columns([3, 1])
    with left:
        if st.session_state.wiz_project:
            proj = next(p for p in all_projects if p['key'] == st.session_state.wiz_project)
            st.markdown(f"**{proj['name']} selected**")
        else:
            st.caption("Select a project to continue")
    with right:
        if st.button("Continue to features", type="primary", use_container_width=True,
                      disabled=not st.session_state.wiz_project, key="wiz_continue_to_features"):
            st.session_state.wiz_step = 1
            st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)


def _render_select_feature():
    proj = next(p for p in _get_projects() if p['key'] == st.session_state.wiz_project)
    features = _get_features_for_project(proj['key'])

    st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Choose a feature</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-subtitle">Focus your test coverage on a feature within your selected project.</div>', unsafe_allow_html=True)
    _render_stepper(1)

    st.markdown('<div class="wiz-selected-bar">', unsafe_allow_html=True)
    sel_col, change_col = st.columns([4, 1])
    with sel_col:
        st.markdown(
            f'<div class="wiz-meta">SELECTED PROJECT</div>'
            f'<div class="wiz-card-title">{proj["name"]}</div>'
            f'<div class="wiz-meta">{len(features)} features &middot; {sum(f.get("stories", 0) for f in features)} stories</div>',
            unsafe_allow_html=True
        )
    with change_col:
        if st.button("Change project", use_container_width=True, key="wiz_change_project"):
            st.session_state.wiz_step = 0
            st.session_state.wiz_project = None
            st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)

    feat_title_col, feat_refresh_col = st.columns([3, 2])
    with feat_title_col:
        st.markdown(f"**Features in {proj['name']}** &nbsp; `{len(features)}`")
    with feat_refresh_col:
        if st.button("Re-fetch from Jira", use_container_width=True, key="wiz_refresh_features"):
            try:
                from chroma_storage import ChromaTestCaseStorage
                ChromaTestCaseStorage().delete_epics_by_project(proj['key'])
            except Exception:
                pass
            st.session_state.wiz_features_by_project.pop(proj['key'], None)
            st.rerun()
    query = st.text_input("Search features", placeholder="Search features...",
                           label_visibility="collapsed", key="wiz_feature_search")
    filtered = [f for f in features if query.lower() in f['name'].lower()] if query else features

    for feat in filtered:
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([4, 1.5, 2, 1.5])
            with c1:
                st.markdown(
                    f'<div class="wiz-card-title">{feat["name"]} <span class="wiz-meta">{feat["key"]}</span></div>'
                    f'<div class="wiz-card-sub">{feat["desc"]}</div>',
                    unsafe_allow_html=True
                )
            with c2:
                st.markdown(f'<div class="wiz-meta">{feat["stories"]} stories</div>', unsafe_allow_html=True)
            with c3:
                st.progress(feat['coverage'])
                st.caption(f"{int(feat['coverage']*100)}% coverage")
            with c4:
                st.markdown(_status_badge(feat['status']), unsafe_allow_html=True)
                if st.button("Select", key=f"wiz_feat_{feat['key']}", use_container_width=True,
                             type="primary" if st.session_state.wiz_feature == feat['key'] else "secondary"):
                    st.session_state.wiz_feature = feat['key']
                    st.rerun()

    st.markdown('<div class="wiz-bottom-bar">', unsafe_allow_html=True)
    left, back_col, right = st.columns([3, 1, 1])
    with left:
        if st.session_state.wiz_feature:
            feat = next(f for f in features if f['key'] == st.session_state.wiz_feature)
            st.markdown(f"**{feat['name']} &middot; {feat['stories']} stories**")
        else:
            st.caption("Select a feature to continue")
    with back_col:
        if st.button("Back to projects", use_container_width=True, key="wiz_back_to_projects"):
            st.session_state.wiz_step = 0
            st.rerun()
    with right:
        if st.button("Continue to stories", type="primary", use_container_width=True,
                      disabled=not st.session_state.wiz_feature, key="wiz_continue_to_stories"):
            st.session_state.wiz_step = 2
            st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)


def _render_select_story():
    proj = next(p for p in _get_projects() if p['key'] == st.session_state.wiz_project)
    feat = next(f for f in _get_features_for_project(proj['key']) if f['key'] == st.session_state.wiz_feature)
    stories = _get_stories_for_feature(proj['key'], feat['key'])

    st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Select a user story</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-subtitle">Choose a story to check its requirements and existing test cases in the database.</div>', unsafe_allow_html=True)
    _render_stepper(2)

    proj_col, feat_col = st.columns(2)
    with proj_col:
        st.caption("PROJECT")
        st.markdown(f"**{proj['name']}**")
    with feat_col:
        st.caption("FEATURE")
        st.markdown(f"**{feat['name']}**")

    list_col, preview_col = st.columns([3, 2])

    with list_col:
        story_title_col, story_refresh_col = st.columns([3, 2])
        with story_title_col:
            st.markdown(f"**User stories** &nbsp; `{len(stories)}`")
        with story_refresh_col:
            if st.button("Re-fetch from Jira", use_container_width=True, key="wiz_refresh_stories"):
                try:
                    from chroma_storage import ChromaTestCaseStorage
                    chroma = ChromaTestCaseStorage()
                    for s in stories:
                        if s.get('id'):
                            chroma.stories.delete(ids=[s['id']])
                except Exception:
                    pass
                st.session_state.wiz_stories_by_feature.pop(feat['key'], None)
                st.rerun()
        query = st.text_input("Search stories", placeholder="Search by story ID or title...",
                               label_visibility="collapsed", key="wiz_story_search")
        filtered = [s for s in stories if query.lower() in s['id'].lower() or query.lower() in s['title'].lower()] if query else stories

        # Default to selecting the first story in the list if none is picked yet.
        if not st.session_state.wiz_story and filtered:
            st.session_state.wiz_story = filtered[0]['id']

        for story in filtered:
            is_selected = st.session_state.wiz_story == story['id']
            label = f'{story["id"]} - {story["title"]}'
            if st.button(label, key=f"wiz_story_row_{story['id']}", use_container_width=True,
                         type="primary" if is_selected else "secondary"):
                st.session_state.wiz_story = story['id']
                st.rerun()

    with preview_col:
        st.markdown("**Story preview**")
        story = next((s for s in stories if s['id'] == st.session_state.wiz_story), None) \
            if st.session_state.wiz_story else None
        if st.session_state.wiz_story and story is None:
            # Selected story no longer exists in the current list (e.g. feature changed
            # or the list was refreshed) - clear the stale selection.
            st.session_state.wiz_story = None
        if story is not None:
            with st.container(border=True):
                st.markdown(f'<div class="wiz-meta-dark">{story["id"]}</div>', unsafe_allow_html=True)
                st.markdown(f'<div class="wiz-card-title">{story["title"]}</div>', unsafe_allow_html=True)
                st.markdown(_status_badge(story.get('status', 'To do')), unsafe_allow_html=True)

                meta_bits = []
                if story.get('priority'):
                    meta_bits.append(f'<span class="wiz-meta-label">Priority:</span> {story["priority"]}')
                if story.get('assignee'):
                    meta_bits.append(f'<span class="wiz-meta-label">Assignee:</span> {story["assignee"]}')
                if story.get('issue_type'):
                    meta_bits.append(f'<span class="wiz-meta-label">Type:</span> {story["issue_type"]}')
                if meta_bits:
                    st.markdown(f'<div class="wiz-meta">{" &nbsp;|&nbsp; ".join(meta_bits)}</div>', unsafe_allow_html=True)
                if story.get('labels'):
                    st.markdown(
                        f'<div class="wiz-meta"><span class="wiz-meta-label">Labels:</span> {story["labels"]}</div>',
                        unsafe_allow_html=True
                    )

                if story.get('description'):
                    st.markdown('<div class="wiz-divider"></div>', unsafe_allow_html=True)
                    st.markdown('<div class="wiz-section-heading">DESCRIPTION</div>', unsafe_allow_html=True)
                    st.markdown(story['description'])

                st.markdown('<div class="wiz-divider"></div>', unsafe_allow_html=True)
                st.markdown('<div class="wiz-section-heading">ACCEPTANCE CRITERIA</div>', unsafe_allow_html=True)
                if story['ac']:
                    for ac in story['ac']:
                        st.markdown(f"- {ac}")
                else:
                    st.caption("No acceptance criteria available.")

                st.markdown('<div class="wiz-divider"></div>', unsafe_allow_html=True)
                if story.get('in_db'):
                    st.markdown(f'<div class="wiz-meta-dark">{story["tests"]} test case(s) linked</div>', unsafe_allow_html=True)
                st.caption("Database - synced" if story['in_db'] else "Not yet imported")
        else:
            st.caption("Select a story on the left to preview its details here.")

    st.markdown('<div class="wiz-bottom-bar">', unsafe_allow_html=True)
    left, back_col, right = st.columns([3, 1, 1])
    with left:
        if st.session_state.wiz_story:
            st.markdown(f"**{st.session_state.wiz_story} selected**")
        else:
            st.caption("Select a story to continue")
    with back_col:
        if st.button("Back to features", use_container_width=True, key="wiz_back_to_features"):
            st.session_state.wiz_step = 1
            st.rerun()
    with right:
        if st.button("Check & generate", type="primary", use_container_width=True,
                      disabled=not st.session_state.wiz_story, key="wiz_check_and_generate"):
            story = next(s for s in stories if s['id'] == st.session_state.wiz_story)
            if not story['in_db']:
                st.session_state.wiz_dialog = 'fetch_from_jira'
            elif story['tests'] == 0:
                st.session_state.wiz_dialog = 'story_available'
            else:
                st.session_state.wiz_dialog = 'tests_exist'
            st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)


def _current_story():
    proj = next(p for p in _get_projects() if p['key'] == st.session_state.wiz_project)
    feat = next(f for f in _get_features_for_project(proj['key']) if f['key'] == st.session_state.wiz_feature)
    story = next(s for s in _get_stories_for_feature(proj['key'], feat['key']) if s['id'] == st.session_state.wiz_story)
    return proj, feat, story


@st.dialog("Fetch requirements from Jira")
def _dialog_fetch_from_jira():
    proj, feat, story = _current_story()
    st.markdown("#### Fetch requirements from Jira")
    st.caption(
        "Story details not found in the database. Fetch details from Jira and generate "
        "test cases using this story and related stories in the same feature?"
    )
    st.markdown(
        f'<div class="wiz-dialog-card">'
        f'<div class="wiz-dialog-breadcrumb">{proj["name"]} / {feat["name"]}</div>'
        f'<div class="wiz-card-title">{story["id"]} - {story["title"]}</div>'
        f'<div class="wiz-meta">No story details found - Jira connection is available</div>'
        f'</div>', unsafe_allow_html=True
    )
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Cancel", use_container_width=True, key="dlg_fetch_cancel"):
            st.session_state.wiz_dialog = None
            st.rerun()
    with c2:
        if st.button("Fetch from Jira & Generate", type="primary", use_container_width=True, key="dlg_fetch_go"):
            st.session_state.wiz_dialog = None
            st.session_state.wiz_step = 3
            st.session_state.wiz_substep = 'generating'
            st.session_state.wiz_gen_started = False
            st.rerun()


@st.dialog("Ready to generate test cases")
def _dialog_story_available():
    proj, feat, story = _current_story()
    st.markdown("#### Ready to generate test cases")
    st.caption("Story details are available. Do you want to generate test cases?")
    st.markdown(
        f'<div class="wiz-dialog-card">'
        f'<div class="wiz-dialog-breadcrumb">{proj["name"]} / {feat["name"]}</div>'
        f'<div class="wiz-card-title">{story["id"]} - {story["title"]}</div>'
        f'<div class="wiz-meta">Story details found - {len(story["ac"])} acceptance criteria - No test cases</div>'
        f'</div>', unsafe_allow_html=True
    )
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Cancel", use_container_width=True, key="dlg_avail_cancel"):
            st.session_state.wiz_dialog = None
            st.rerun()
    with c2:
        if st.button("Generate Test Cases", type="primary", use_container_width=True, key="dlg_avail_go"):
            st.session_state.wiz_dialog = None
            st.session_state.wiz_step = 3
            st.session_state.wiz_substep = 'generating'
            st.session_state.wiz_gen_started = False
            st.rerun()


@st.dialog("Test cases already exist")
def _dialog_tests_exist():
    proj, feat, story = _current_story()
    st.markdown("#### Test cases already exist")
    st.caption("Test cases already exist. Do you want to override them and generate new test cases?")
    st.markdown(
        f'<div class="wiz-dialog-card">'
        f'<div class="wiz-dialog-breadcrumb">{proj["name"]} / {feat["name"]}</div>'
        f'<div class="wiz-card-title">{story["id"]} - {story["title"]}</div>'
        f'<div class="wiz-meta">{story["tests"]} test cases found - {story.get("version", "")}</div>'
        f'</div>'
        f'<div class="wiz-dialog-note">Regeneration replaces the current test cases after your review and save.</div>',
        unsafe_allow_html=True
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("Cancel", use_container_width=True, key="dlg_exist_cancel"):
            st.session_state.wiz_dialog = None
            st.rerun()
    with c2:
        if st.button("View Existing Test Cases", use_container_width=True, key="dlg_exist_view"):
            st.session_state.wiz_dialog = None
            st.session_state.wiz_view = 'library'
            st.rerun()
    with c3:
        if st.button("Override & Regenerate", type="primary", use_container_width=True, key="dlg_exist_override"):
            st.session_state.wiz_dialog = None
            st.session_state.wiz_step = 3
            st.session_state.wiz_substep = 'generating'
            st.session_state.wiz_gen_started = False
            st.rerun()


def _selector_pill_row():
    proj, feat, story = _current_story()
    c1, c2, c3 = st.columns(3)
    with c1:
        st.caption("PROJECT")
        st.markdown(f"**{proj['name']}**")
    with c2:
        st.caption("FEATURE")
        st.markdown(f"**{feat['name']}**")
    with c3:
        st.caption("STORY")
        st.markdown(f"**{story['id']} - {story['title']}**")


def _render_generation_progress():
    proj, feat, story = _current_story()

    top_left, top_right = st.columns([5, 1])
    with top_left:
        st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
        st.markdown('<div class="wiz-title">Turning requirements into coverage</div>', unsafe_allow_html=True)
        st.markdown('<div class="wiz-subtitle">AI is creating test cases using your selected story and related feature context.</div>', unsafe_allow_html=True)
    with top_right:
        st.markdown('<div style="text-align:right;color:#2f6fed;font-weight:700;margin-top:8px;">Generating</div>', unsafe_allow_html=True)

    _render_stepper(3)
    _selector_pill_row()

    main_col, side_col = st.columns([2, 1])

    with main_col:
        with st.container(border=True):
            title_col, pct_col = st.columns([3, 1])
            with title_col:
                st.markdown('**Generating your test cases**')
                st.caption("This usually takes less than a minute.")
            pct_slot = pct_col.empty()
            progress_slot = st.empty()
            steps_slot = st.empty()
            elapsed_slot = st.empty()

            n = len(MOCK_GENERATION_STEPS)
            active_idx = st.session_state.get('wiz_gen_active_idx', 0) if st.session_state.get('wiz_gen_started') else 0

            def render_state(active_idx, pct, elapsed):
                pct_slot.markdown(f'<div class="wiz-gen-pct">{pct}%</div>', unsafe_allow_html=True)
                progress_slot.progress(pct / 100)
                rows = []
                for i, gs in enumerate(MOCK_GENERATION_STEPS):
                    if i < active_idx:
                        icon, cls, timelabel = "&#10003;", "icon-done", f"{(i + 1) * 2}s"
                    elif i == active_idx:
                        icon, cls, timelabel = "&#8635;", "icon-active", "In progress"
                    else:
                        icon, cls, timelabel = str(i + 1), "icon-pending", "Pending"
                    rows.append(
                        f'<div class="wiz-gen-step"><div><span class="wiz-gen-icon {cls}">{icon}</span>'
                        f'<span class="wiz-gen-step-name">{gs["name"]}</span><br>'
                        f'<span class="wiz-gen-step-detail" style="margin-left:26px;">{gs["detail"]}</span></div>'
                        f'<div class="wiz-meta">{timelabel}</div></div>'
                    )
                steps_slot.markdown("".join(rows), unsafe_allow_html=True)
                elapsed_slot.markdown(f'<div class="wiz-bottom-bar"><span class="wiz-meta">Elapsed {elapsed} seconds</span></div>', unsafe_allow_html=True)

            if not st.session_state.get('wiz_gen_started'):
                st.session_state.wiz_gen_started = True
                for i in range(n):
                    pct = int(((i + 1) / n) * 100)
                    render_state(i, pct, (i + 1) * 2)
                    time.sleep(0.5)
                st.session_state.wiz_substep = 'review'
                st.rerun()
            else:
                render_state(n - 1, 100, n * 2)

            st.button("Cancel generation", key="wiz_cancel_generation")

    with side_col:
        st.markdown(
            f'<div class="wiz-side-card"><b>Grounded in your requirements</b><br><br>'
            f'<div class="wiz-meta">{story["id"]}</div>{story["title"]} &#10003;<br><br>'
            f'<div class="wiz-meta">{len(story["ac"])} acceptance criteria</div>Loaded from your database &#10003;<br><br>'
            f'<div class="wiz-meta">{max(feat["stories"] - 1, 0)} related stories</div>Within {feat["name"]} &#10003;'
            f'</div>', unsafe_allow_html=True
        )
        st.markdown(
            '<div class="wiz-side-card"><b>Live activity</b> <span style="color:#16a34a;">Live</span><br><br>'
            '<div class="wiz-activity-line"><span class="wiz-activity-time">10:41:02</span>Requirements retrieved successfully</div>'
            '<div class="wiz-activity-line"><span class="wiz-activity-time">10:41:09</span>Related story context assembled</div>'
            '<div class="wiz-activity-line"><span class="wiz-activity-time">10:41:14</span>Generating discount validation scenarios...</div>'
            '</div>', unsafe_allow_html=True
        )


def _render_review_test_cases():
    proj, feat, story = _current_story()

    if 'wiz_tests' not in st.session_state or st.session_state.get('wiz_tests_story') != story['id']:
        st.session_state.wiz_tests = [dict(t) for t in MOCK_GENERATED_TESTS]
        st.session_state.wiz_tests_story = story['id']

    st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Review and approve test cases</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-subtitle">Edit, approve, regenerate, export, or save the generated test cases.</div>', unsafe_allow_html=True)
    _render_stepper(3)
    _selector_pill_row()

    st.markdown(
        '<div class="wiz-success-banner">Test cases generated successfully. Review the details below before saving.</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        f'<div class="wiz-stat-row">{len(st.session_state.wiz_tests)} test cases &middot; '
        f'{sum(1 for t in st.session_state.wiz_tests if t["priority"] == "High")} high priority &middot; '
        f'Story {story["id"]}</div>',
        unsafe_allow_html=True
    )

    for i, tc in enumerate(st.session_state.wiz_tests):
        with st.container(border=True):
            head_col, badge_col = st.columns([4, 2])
            with head_col:
                st.markdown(f'<div class="wiz-card-title">{tc["id"]} &middot; {tc["title"]}</div>', unsafe_allow_html=True)
            with badge_col:
                st.markdown(
                    f'<div style="text-align:right;">'
                    f'<span class="priority-chip priority-{tc["priority"]}">{tc["priority"]}</span>&nbsp;'
                    f'<span class="type-chip">{tc["type"]}</span></div>',
                    unsafe_allow_html=True
                )

            with st.expander("Edit details", expanded=False):
                tc["preconditions"] = st.text_area("Preconditions", tc["preconditions"], key=f"tc_pre_{i}")
                tc["steps"] = st.text_area("Steps", tc["steps"], key=f"tc_steps_{i}")
                tc["test_data"] = st.text_input("Test data", tc["test_data"], key=f"tc_data_{i}")
                tc["expected"] = st.text_area("Expected result", tc["expected"], key=f"tc_exp_{i}")
                pc1, pc2 = st.columns(2)
                with pc1:
                    tc["priority"] = st.selectbox("Priority", ["High", "Medium", "Low"],
                                                   index=["High", "Medium", "Low"].index(tc["priority"]),
                                                   key=f"tc_prio_{i}")
                with pc2:
                    tc["type"] = st.selectbox("Test type", ["Functional", "Negative", "Boundary", "Regression"],
                                               index=["Functional", "Negative", "Boundary", "Regression"].index(tc["type"])
                                               if tc["type"] in ["Functional", "Negative", "Boundary", "Regression"] else 0,
                                               key=f"tc_type_{i}")

    st.markdown('<div class="wiz-bottom-bar">', unsafe_allow_html=True)
    back_col, regen_col, export_col, save_col = st.columns([1, 1, 1, 1])
    with back_col:
        if st.button("Back to story", use_container_width=True, key="wiz_review_back"):
            st.session_state.wiz_step = 2
            st.rerun()
    with regen_col:
        if st.button("Regenerate", use_container_width=True, key="wiz_review_regen"):
            st.session_state.wiz_substep = 'generating'
            st.session_state.wiz_gen_started = False
            st.rerun()
    with export_col:
        st.button("Export to Excel", use_container_width=True, key="wiz_review_export")
    with save_col:
        if st.button("Approve & save", type="primary", use_container_width=True, key="wiz_review_save"):
            st.success(f"Saved {len(st.session_state.wiz_tests)} test cases for {story['id']}.")
    st.markdown('</div>', unsafe_allow_html=True)


def _render_test_case_library():
    proj, feat, story = _current_story()
    tests = MOCK_EXISTING_TESTS.get(story['id'], [])

    if st.button("Back to test case generator", key="lib_back_to_wizard"):
        st.session_state.wiz_view = 'wizard'
        st.session_state.wiz_step = 2
        st.rerun()

    title_col, action_col = st.columns([3, 2])
    with title_col:
        st.markdown(
            f'<div class="wiz-kicker">TEST CASE LIBRARY / {proj["name"].upper()}</div>',
            unsafe_allow_html=True
        )
        st.markdown(f'<div class="wiz-title">{story["title"]}</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="wiz-subtitle">View the existing, approved test cases linked to story {story["id"]}.</div>',
            unsafe_allow_html=True
        )
    with action_col:
        st.markdown('<div style="height:10px;"></div>', unsafe_allow_html=True)
        exp_col, regen_col = st.columns(2)
        with exp_col:
            st.button("Export to Excel", use_container_width=True, key="lib_export")
        with regen_col:
            if st.button("Override & Regenerate", type="primary", use_container_width=True, key="lib_regen"):
                st.session_state.wiz_view = 'wizard'
                st.session_state.wiz_step = 3
                st.session_state.wiz_substep = 'generating'
                st.session_state.wiz_gen_started = False
                st.rerun()

    with st.container(border=True):
        info_col, badge_col = st.columns([4, 2])
        with info_col:
            st.markdown(
                f'<div class="wiz-dialog-breadcrumb">{proj["name"]} / {feat["name"]}</div>'
                f'<div class="wiz-card-title">{story["id"]} &middot; {story["title"]}</div>',
                unsafe_allow_html=True
            )
        with badge_col:
            st.markdown(
                f'<div style="text-align:right;">'
                f'<span class="wiz-badge badge-green">Approved</span>&nbsp;'
                f'<span class="wiz-meta">{story.get("version", "Version 1")}</span>&nbsp;&nbsp;'
                f'<span class="wiz-meta">Open in Jira</span></div>',
                unsafe_allow_html=True
            )

    st.markdown(
        '<div class="wiz-success-banner">These test cases are already in your database.<br>'
        'You can export this version or regenerate a new draft. Existing cases are replaced '
        'only when a new version is approved and saved.</div>',
        unsafe_allow_html=True
    )

    head_col, search_col, prio_col, type_col = st.columns([3, 3, 1.5, 1.5])
    with head_col:
        st.markdown(f"**Existing test cases** &nbsp; `{len(tests)}`")
        st.caption(f"{story.get('version', 'Version 1')} &middot; Approved by Jamie Davis &middot; Oct 27, 2026")
    with search_col:
        st.text_input("Search test cases", placeholder="Search test cases...",
                       label_visibility="collapsed", key="lib_search")
    with prio_col:
        st.selectbox("Priority filter", ["All priorities", "High", "Medium", "Low"],
                      label_visibility="collapsed", key="lib_priority_filter")
    with type_col:
        st.selectbox("Type filter", ["All types", "Functional", "Negative", "Boundary", "Security", "Regression"],
                      label_visibility="collapsed", key="lib_type_filter")

    query = st.session_state.get("lib_search", "") or ""
    prio_filter = st.session_state.get("lib_priority_filter", "All priorities")
    type_filter = st.session_state.get("lib_type_filter", "All types")

    filtered = tests
    if query:
        filtered = [t for t in filtered if query.lower() in t['title'].lower() or query.lower() in t['id'].lower()]
    if prio_filter != "All priorities":
        filtered = [t for t in filtered if t['priority'] == prio_filter]
    if type_filter != "All types":
        filtered = [t for t in filtered if t['type'] == type_filter]

    header_cols = st.columns([0.4, 2.2, 1.8, 1.8, 1.6, 2, 1, 1, 0.4])
    headers = ["", "Test Case Title", "Preconditions", "Steps", "Test Data", "Expected Results", "Priority", "Test Type", ""]
    for col, h in zip(header_cols, headers):
        col.markdown(f'<span class="wiz-meta"><b>{h}</b></span>', unsafe_allow_html=True)

    for i, tc in enumerate(filtered):
        row_cols = st.columns([0.4, 2.2, 1.8, 1.8, 1.6, 2, 1, 1, 0.4])
        row_cols[0].checkbox("", key=f"lib_sel_{i}", label_visibility="collapsed")
        row_cols[1].markdown(
            f'<div class="wiz-meta">{tc["id"]}</div><div class="wiz-card-title">{tc["title"]}</div>',
            unsafe_allow_html=True
        )
        row_cols[2].markdown(f'<div class="wiz-meta">{tc["preconditions"]}</div>', unsafe_allow_html=True)
        row_cols[3].markdown(f'<div class="wiz-meta">{tc["steps"].replace(chr(10), "<br>")}</div>', unsafe_allow_html=True)
        row_cols[4].markdown(f'<div class="wiz-meta">{tc["test_data"]}</div>', unsafe_allow_html=True)
        row_cols[5].markdown(f'<div class="wiz-meta">{tc["expected"]}</div>', unsafe_allow_html=True)
        row_cols[6].markdown(f'<span class="priority-chip priority-{tc["priority"]}">{tc["priority"]}</span>', unsafe_allow_html=True)
        row_cols[7].markdown(f'<span class="type-chip">{tc["type"]}</span>', unsafe_allow_html=True)
        row_cols[8].markdown('<span class="wiz-meta">&#8942;</span>', unsafe_allow_html=True)
        st.markdown('<div class="wiz-divider" style="margin:6px 0;"></div>', unsafe_allow_html=True)
