"""
New Test Case Generator UI (wizard-style: Select Project -> Select Epic ->
Select Story -> Generate & Review), built to match the Figma mockups.

NOTE: This screen currently uses static mock data only. Backend wiring
(Jira + ChromaDB) will be connected in a later pass.
"""
import json
import os
import re
import time
from contextlib import contextmanager
from datetime import datetime
import streamlit as st
from config import Config
from wizard_mock_data import MOCK_GENERATED_TESTS


STEPS = ["Select project", "Select epic", "Select story", "Generate & review"]

USER_PREFS_FILE = "wizard_user_prefs.json"
MAX_RECENT_PROJECTS = 5


def _load_user_prefs():
    """Loads persisted favorite/recent project keys from a local JSON file so
    they survive across app restarts, not just within one browser session."""
    try:
        if os.path.exists(USER_PREFS_FILE):
            with open(USER_PREFS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {
                    "favorite_projects": list(data.get("favorite_projects", [])),
                    "recent_projects": list(data.get("recent_projects", [])),
                }
    except Exception as e:
        print(f"[WIZ] Failed to load user preferences: {e}")
    return {"favorite_projects": [], "recent_projects": []}


def _save_user_prefs():
    """Persists the current session's favorite/recent project keys to disk."""
    try:
        with open(USER_PREFS_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "favorite_projects": st.session_state.get("wiz_favorite_projects", []),
                "recent_projects": st.session_state.get("wiz_recent_projects", []),
            }, f)
    except Exception as e:
        print(f"[WIZ] Failed to save user preferences: {e}")


def _ensure_prefs_loaded():
    if "wiz_favorite_projects" not in st.session_state or "wiz_recent_projects" not in st.session_state:
        prefs = _load_user_prefs()
        st.session_state.wiz_favorite_projects = prefs["favorite_projects"]
        st.session_state.wiz_recent_projects = prefs["recent_projects"]


def _toggle_favorite_project(project_key):
    _ensure_prefs_loaded()
    favorites = st.session_state.wiz_favorite_projects
    if project_key in favorites:
        favorites.remove(project_key)
    else:
        favorites.append(project_key)
    _save_user_prefs()


def _record_recent_project(project_key):
    """Moves project_key to the front of the recently-used list, capped at
    MAX_RECENT_PROJECTS, and persists it."""
    _ensure_prefs_loaded()
    recents = st.session_state.wiz_recent_projects
    if project_key in recents:
        recents.remove(project_key)
    recents.insert(0, project_key)
    st.session_state.wiz_recent_projects = recents[:MAX_RECENT_PROJECTS]
    _save_user_prefs()


@contextmanager
def _page_loading_overlay(text):
    """Show a full-page, centered loading overlay (spinner + message) while the
    wrapped block runs, instead of Streamlit's default small inline spinner.
    The overlay covers the whole viewport and is removed as soon as the block
    finishes.
    """
    placeholder = st.empty()
    placeholder.markdown(
        f"""
        <div style="position:fixed; inset:0; width:100vw; height:100vh;
                    background:rgba(255,255,255,0.9); z-index:2147483647;
                    display:flex; flex-direction:column; align-items:center;
                    justify-content:center;">
            <div class="wiz-page-spinner"></div>
            <div style="margin-top:18px; font-size:16px; font-weight:600; color:#1f2937;">{text}</div>
        </div>
        <style>
        .wiz-page-spinner {{
            border: 4px solid #e2e8f0;
            border-top: 4px solid #2f6fed;
            border-radius: 50%;
            width: 48px;
            height: 48px;
            animation: wiz-page-spin 0.8s linear infinite;
        }}
        @keyframes wiz-page-spin {{
            0% {{ transform: rotate(0deg); }}
            100% {{ transform: rotate(360deg); }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    # Force the overlay markup to actually be sent to the browser before the
    # (synchronous, blocking) work inside the `with` block runs. Without this,
    # Streamlit can batch the pending delta together with everything the
    # wrapped block produces and only flush it once the block finishes -
    # so the overlay never visibly appears, it just looks like the page
    # hangs until the result shows up.
    time.sleep(0.05)
    try:
        yield
    finally:
        placeholder.empty()


def _scroll_to_top():
    """Scrolls the main page viewport back to the top. Used right after
    Generate/Regenerate, Approve & Save, and Push to Jira complete, so the
    user lands on the top success-message banner instead of staying
    scrolled down at the bottom of a long test-case list.

    Tries every known Streamlit scroll-container selector (which one is
    actually the scrolling element varies by Streamlit version) and retries
    a few times, since the content can still be re-rendering/growing for a
    moment right after a rerun.
    """
    import streamlit.components.v1 as components
    components.html(
        """
        <script>
            function wizScrollAppToTop() {
                var doc = window.parent.document;
                var selectors = [
                    '[data-testid="stAppViewContainer"]',
                    '[data-testid="stMain"]',
                    'section.main',
                    '.main',
                ];
                selectors.forEach(function (sel) {
                    var el = doc.querySelector(sel);
                    if (el) { el.scrollTop = 0; }
                });
                doc.documentElement.scrollTop = 0;
                doc.body.scrollTop = 0;
                window.parent.scrollTo(0, 0);
            }
            wizScrollAppToTop();
            setTimeout(wizScrollAppToTop, 50);
            setTimeout(wizScrollAppToTop, 200);
            setTimeout(wizScrollAppToTop, 500);
        </script>
        """,
        height=1,
    )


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
                    # Feature/story counts are resolved lazily (only for the
                    # project the user actually selects) to avoid an expensive
                    # live Jira epic-fetch for every project on this list screen.
                    fetched.append({
                        "key": key,
                        "name": name,
                        "desc": rp.get('projectTypeKey', 'Jira project'),
                        "features": None,
                        "stories": None,
                        "updated": "Synced from Jira",
                    })
            except Exception as e:
                print(f"Failed to fetch projects from Jira: {e}")
                fetched = []
        print(f"Fetched {len(fetched)} project(s) from Jira.")
        st.session_state.wiz_live_projects = fetched

    return st.session_state.wiz_live_projects or []


def _is_story_or_bug_type(issue_type):
    """Returns True if the given Jira issue type should be treated as a Story.

    Only "Story" and "Bug" are accepted as child work items under a
    Feature/Epic. All other types (Test, Sub Execution, Task, etc.) are
    excluded from the Stories collection, counts, and UI.
    """
    return str(issue_type or '').strip().lower() in ('story', 'bug')


def _filter_stories_and_bugs(raw_issues):
    """Filters raw Jira issues (as returned by get_stories_in_epic) down to
    only Type = Story or Type = Bug, per the child work-item filtering rule."""
    filtered = []
    for issue in raw_issues or []:
        issue_type = (issue.get('fields', {}) or {}).get('issuetype', {}).get('name', '')
        if _is_story_or_bug_type(issue_type):
            filtered.append(issue)
    return filtered


def _epic_coverage_stats(chroma, epic_key, jira_service=None, fallback_story_count=0):
    """Returns (story_count, coverage) for an epic using ChromaDB stats.

    coverage = fraction of the epic's stories that already have at least
    one generated test case linked to them (0.0 - 1.0).
    If ChromaDB has no stories recorded yet for this epic (e.g. stories were
    never imported into the local DB), falls back to a live Jira story count
    with 0% coverage, since coverage can't be known without imported stories.
    """
    story_count = fallback_story_count
    coverage = 0.0
    try:
        # Filter to Story/Bug only - chroma.get_statistics_by_epic() counts every
        # stored row regardless of type, which would include stale cached
        # Test/Sub Execution/Task entries from before this filter existed.
        stored_stories = [
            s for s in (chroma.get_stories_by_epic(epic_key) or [])
            if _is_story_or_bug_type(s.get('issue_type', ''))
        ]
        total_stories = len(stored_stories)
        if total_stories:
            story_count = total_stories
            stories_with_tests = len([
                s for s in stored_stories if int(s.get('test_case_count', '0') or 0) > 0
            ])
            coverage = stories_with_tests / total_stories
        elif jira_service is not None:
            try:
                story_count = len(_filter_stories_and_bugs(jira_service.get_stories_in_epic(epic_key)))
            except Exception:
                pass
    except Exception:
        pass
    return story_count, coverage


def _epic_to_feature_dict(epic_meta, chroma=None, jira_service=None):
    """Convert a ChromaDB epic metadata dict into the feature dict shape the UI expects."""
    epic_key = epic_meta.get("epic_key", "")
    fallback_story_count = int(epic_meta.get("story_count", "0") or 0)
    story_count, coverage = (fallback_story_count, 0.0)
    if chroma is not None and epic_key:
        story_count, coverage = _epic_coverage_stats(
            chroma, epic_key, jira_service=jira_service, fallback_story_count=fallback_story_count
        )

    in_db = False
    if chroma is not None and epic_key:
        try:
            in_db = len(chroma.get_stories_by_epic(epic_key)) > 0
        except Exception:
            in_db = False

    return {
        "key": epic_key,
        "name": epic_meta.get("epic_name", ""),
        "stories": story_count,
        "coverage": coverage,
        "status": epic_meta.get("status", "To Do"),
        "last_updated": epic_meta.get("last_updated", ""),
        "in_db": in_db,
    }


def _get_features_for_project(project_key):
    """Returns the list of features (epics) to show for the selected project.

    First checks ChromaDB for epics already tagged with this project key
    (stored there on a previous visit). If none are found, fetches epics
    live from Jira, stores them in ChromaDB tagged with the project key,
    then returns them. Cached per-project in session state to avoid
    redundant Jira/ChromaDB calls within the same session.

    For each epic, the story count and coverage percentage are computed
    from the epic's actual linked stories/test cases (via ChromaDB, falling
    back to a live Jira story count) - not hardcoded.
    """
    if 'wiz_features_by_project' not in st.session_state:
        st.session_state.wiz_features_by_project = {}

    cache = st.session_state.wiz_features_by_project
    if project_key in cache:
        return cache[project_key]

    features = []
    try:
        chroma = _get_chroma()
        jira_service = st.session_state.get('jira_service')

        stored_epics = chroma.get_epics_by_project(project_key)
        if stored_epics:
            print(f"Project {project_key}: found {len(stored_epics)} cached epic(s)/feature(s) in ChromaDB.")
            # One bulk ChromaDB query for all epics' story stats instead of
            # 2 queries per epic (get_statistics_by_epic + get_stories_by_epic
            # inside _epic_to_feature_dict) - avoids 2N local queries on
            # projects with many cached epics.
            epic_keys = [e.get("epic_key", "") for e in stored_epics if e.get("epic_key")]
            stats_by_epic = chroma.get_epic_story_stats_by_project(epic_keys)

            for epic_meta in stored_epics:
                epic_key = epic_meta.get("epic_key", "")
                fallback_story_count = int(epic_meta.get("story_count", "0") or 0)
                stats = stats_by_epic.get(epic_key)
                if stats and stats.get("total_stories"):
                    story_count = stats["total_stories"]
                    coverage = stats["stories_with_tests"] / story_count
                    in_db = True
                else:
                    story_count = fallback_story_count
                    coverage = 0.0
                    in_db = False
                features.append({
                    "key": epic_key,
                    "name": epic_meta.get("epic_name", ""),
                    "stories": story_count,
                    "coverage": coverage,
                    "status": epic_meta.get("status", "To Do"),
                    "last_updated": epic_meta.get("last_updated", ""),
                    "in_db": in_db,
                })
            for f in features:
                print(f"  Epic/Feature {f['key']} ({f['name']}): {f['stories']} stories, "
                      f"{int(f['coverage'] * 100)}% coverage")
        else:
            if jira_service is not None:
                raw_epics = jira_service.get_epics_for_project(project_key)
                print(f"Project {project_key}: fetched {len(raw_epics)} epic(s)/feature(s) live from Jira.")

                epic_keys = [e.get('key', '') for e in raw_epics if e.get('key')]
                # Batch (and, for many epics, parallel-chunk) story counts in
                # a single pass instead of one Jira call per epic - this is
                # the main fix for the "select project -> retrieve epics"
                # slowness on projects with many epics.
                story_counts = jira_service.get_story_counts_for_epics(project_key, epic_keys)

                epics_to_store = []
                for epic in raw_epics:
                    epic_key = epic.get('key', '')
                    fields = epic.get('fields', {}) or {}
                    epic_name = fields.get('summary', epic_key)
                    description = jira_service._extract_text_from_adf(fields.get('description', '')) or ''
                    status = (fields.get('status') or {}).get('name', 'To Do')
                    story_count = story_counts.get(epic_key, 0)

                    # This is a first-time fetch for this project (no cached
                    # epics existed yet), so no stories have been imported
                    # into ChromaDB for any of these epics either - coverage
                    # and in_db are always 0.0/False by definition here, no
                    # need to query ChromaDB per epic to confirm that.
                    coverage = 0.0
                    in_db = False

                    print(f"  Epic/Feature {epic_key} ({epic_name}): {story_count} stories under it, "
                          f"{int(coverage * 100)}% coverage")

                    epics_to_store.append({
                        "epic_key": epic_key,
                        "epic_name": epic_name,
                        "description": description,
                        "status": status,
                        "story_count": story_count,
                        "project_key": project_key,
                    })
                    features.append({
                        "key": epic_key,
                        "name": epic_name,
                        "stories": story_count,
                        "coverage": coverage,
                        "status": status,
                        "last_updated": datetime.now().isoformat(),
                        "in_db": in_db,
                    })

                # Write all epics to ChromaDB in a single batched upsert
                # (one embedding pass for the whole project) instead of one
                # store_epic() call per epic.
                chroma.store_epics_batch(epics_to_store, project_key=project_key)
    except Exception as e:
        print(f"Failed to load features for project {project_key}: {e}")
        features = []

    cache[project_key] = features
    return features


_AC_CHECKBOX_RE = re.compile(r'^-\s*\[([ xX])\]\s*(.*)$')


def _parse_ac_items(ac_text):
    """Parse the acceptance-criteria markdown (produced by `_adf_to_markdown`,
    which renders Jira's checklist field as nested "- [ ] text" lines) into a
    list of {"text", "depth", "checked"} dicts the UI can render as an indented
    checklist that looks the same as Jira's Acceptance Criteria panel.

    Falls back to treating each non-empty line as a flat, unchecked item if the
    text doesn't use the checkbox syntax (e.g. older cached plain-text data).
    """
    items = []
    if not ac_text:
        return items
    for line in ac_text.split("\n"):
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        depth = indent // 2
        stripped = line.strip()
        match = _AC_CHECKBOX_RE.match(stripped)
        if match:
            checked = match.group(1).lower() == "x"
            text = match.group(2).strip()
        else:
            checked = False
            text = stripped.strip("-• ").strip()
        if text:
            items.append({"text": text, "depth": depth, "checked": checked})
    return items


def _split_test_counts(test_cases):
    """Split a list of ChromaDB test case dicts (as returned by
    get_test_cases_by_story) into (ai_generated_count, jira_linked_count)
    based on each test case's 'source' tag."""
    jira_count = sum(1 for tc in test_cases if tc.get('source') == 'xray')
    ai_count = len(test_cases) - jira_count
    return ai_count, jira_count


def _story_meta_to_ui_dict(story_meta, chroma=None):
    """Convert a ChromaDB story metadata dict into the shape the Select Story UI expects."""
    story_key = story_meta.get("story_key", "")
    test_count = int(story_meta.get("test_case_count", "0") or 0)
    ai_tests, jira_tests = 0, 0
    if chroma is not None and story_key:
        try:
            test_cases = chroma.get_test_cases_by_story(story_key)
            test_count = len(test_cases)
            ai_tests, jira_tests = _split_test_counts(test_cases)
        except Exception:
            pass
    ac_text = story_meta.get("acceptance_criteria", "") or ""
    ac_items = _parse_ac_items(ac_text)
    ac_list = [item["text"] for item in ac_items]
    return {
        "id": story_meta.get("story_key", ""),
        "title": story_meta.get("title", ""),
        "status": story_meta.get("status", "To do"),
        "in_db": True,
        "tests": test_count,
        "ai_tests": ai_tests,
        "jira_tests": jira_tests,
        "ac": ac_list,
        "ac_items": ac_items,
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
            parsed = jira_service._adf_to_markdown(value)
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

    def _normalize_heading(line):
        # Strip markdown heading/bold markup (e.g. "### Acceptance Criteria",
        # "**Acceptance Criteria**") so heading detection still works on the
        # markdown-formatted text produced by `_adf_to_markdown`.
        s = line.strip().lstrip('#').strip()
        s = s.strip('*').strip()
        return s.lower()

    desc_lines, ac_lines = [], []
    section = "description"
    for line in full_text.split("\n"):
        stripped = line.strip()
        lower = _normalize_heading(stripped)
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

    # Preserve interior blank lines (they separate Markdown paragraphs / are
    # part of fenced code blocks produced by `_adf_to_markdown`) - only trim
    # leading/trailing blank lines from each section.
    def _trim_blank_edges(lines):
        start, end = 0, len(lines)
        while start < end and not lines[start].strip():
            start += 1
        while end > start and not lines[end - 1].strip():
            end -= 1
        return lines[start:end]

    description = "\n".join(_trim_blank_edges(desc_lines))
    acceptance_criteria = "\n".join(_trim_blank_edges(ac_lines))
    return description, acceptance_criteria


def _fetch_and_store_existing_tests_for_story(chroma, xray_client, story_key, feature_key, project_key):
    """Pull any test cases already linked to this story in Xray and store them
    in ChromaDB (tagged with epic_key/project_key), so the feature's test-case
    pool is populated as soon as the feature/story is opened - not only after
    a new AI generation is approved. Returns the number of test cases now
    linked to this story (existing count if nothing new was fetched)."""
    try:
        existing_count = len(chroma.get_test_cases_by_story(story_key))
    except Exception:
        existing_count = 0

    # Always re-query Jira/Xray live for this story's linked tests (instead of
    # skipping when Jira-sourced tests already exist in ChromaDB), so newly
    # added/removed tests in Jira's Sub Test Execution are picked up on every
    # story click, not just the first time or only while the count is 0.
    if xray_client is None:
        return existing_count

    try:
        test_keys = xray_client.get_tests_for_story(story_key)
    except Exception as e:
        print(f"[WIZ] Could not fetch Xray tests for story {story_key}: {e}")
        test_keys = []

    # Tests are often not linked directly to the story via a Jira issue-link;
    # instead they live inside a "Sub Test Execution" subtask created under
    # the story (e.g. by a previous Xray push). get_tests_for_story() alone
    # misses those entirely, so also resolve the story's Sub Test Execution
    # (if any) and pull its tests, merging/deduping with directly-linked ones.
    try:
        from jira_service import JiraService
        sub_exec_key = JiraService().get_sub_test_execution_key(story_key)
        if sub_exec_key:
            exec_test_keys = xray_client.get_tests_from_test_execution(sub_exec_key)
            for tk in exec_test_keys:
                if tk not in test_keys:
                    test_keys.append(tk)
    except Exception as e:
        print(f"[WIZ] Could not fetch Xray tests from Sub Test Execution for story {story_key}: {e}")

    # Remove any already-stored Jira/Xray test case for this story that is no
    # longer in the live linked-test list (e.g. unlinked/deleted in Jira), so
    # the count shrinks correctly instead of only ever growing.
    try:
        already_stored_xray_keys = {
            tc.get('test_case_key') or tc.get('test_key')
            for tc in chroma.get_test_cases_by_story(story_key)
            if tc.get('source') == 'xray'
        }
        already_stored_xray_keys.discard(None)
    except Exception:
        already_stored_xray_keys = set()

    stale_keys = already_stored_xray_keys - set(test_keys)
    if stale_keys:
        try:
            chroma.test_cases.delete(ids=list(stale_keys))
        except Exception as e:
            print(f"[WIZ] Failed to remove unlinked Xray test(s) {stale_keys} for story {story_key}: {e}")

    if not test_keys:
        return len(set(test_keys))

    # Only fetch full test details+steps (an expensive per-test GraphQL call)
    # for keys we don't already have stored - this keeps the live "linked in
    # Jira" count accurate on every click (cheap list calls above still run
    # every time) without re-downloading unchanged test details/steps for
    # tests we've already fetched before.
    new_keys = [tk for tk in test_keys if tk not in already_stored_xray_keys]

    if new_keys:
        def _fetch_one(test_key):
            details = xray_client.get_test_details_with_steps(test_key)
            return test_key, details

        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=min(8, len(new_keys))) as executor:
            futures = {executor.submit(_fetch_one, tk): tk for tk in new_keys}
            for future in as_completed(futures):
                test_key = futures[future]
                try:
                    _, details = future.result()
                    chroma.store_test_case_with_epic(
                        epic_key=feature_key,
                        source='xray',
                        test_case_key=details.get('key', test_key),
                        story_key=story_key,
                        title=details.get('title', test_key),
                        steps=details.get('steps', []),
                        project_key=project_key,
                        feature_id=feature_key,
                    )
                except Exception as e:
                    print(f"[WIZ] Failed to fetch/store Xray test {test_key} for story {story_key}: {e}")

    return len(test_keys)


def _ensure_story_tests_synced(feature_key, project_key, story_key):
    """Fetches/stores any Jira/Xray-linked tests for a single story every time
    it's opened/selected in the Select Story screen, and refreshes that
    story's cached test counts in `wiz_stories_by_feature`. This always
    re-queries Jira/Xray live on every story click (no "already synced this
    session" short-circuit), so newly added/removed tests in Jira are always
    reflected immediately - at the cost of an extra Jira/Xray lookup on each
    click."""
    try:
        chroma = _get_chroma()
        xray_client = _get_xray_client()
        _fetch_and_store_existing_tests_for_story(chroma, xray_client, story_key, feature_key, project_key)
        test_cases = chroma.get_test_cases_by_story(story_key)
        ai_tests, jira_tests = _split_test_counts(test_cases)

        cache = st.session_state.get('wiz_stories_by_feature', {})
        for s in cache.get(feature_key, []):
            if s.get('id') == story_key:
                s['tests'] = len(test_cases)
                s['ai_tests'] = ai_tests
                s['jira_tests'] = jira_tests
                break
    except Exception as e:
        print(f"[WIZ] Failed to sync tests for story {story_key}: {e}")


def _get_chroma():
    """Returns a cached ChromaTestCaseStorage instance for this session instead
    of reconnecting/reloading it on every call, which was a major source of
    slowdown (every story click re-ran this setup)."""
    if 'wiz_chroma' not in st.session_state:
        from chroma_storage import ChromaTestCaseStorage
        st.session_state.wiz_chroma = ChromaTestCaseStorage()
    return st.session_state.wiz_chroma


def _get_xray_client():
    """Returns a cached, already-authenticated XrayCloudClient for this session
    instead of re-authenticating (a network round trip) on every call."""
    if 'wiz_xray_client' not in st.session_state:
        try:
            from xray_client import XrayCloudClient
            client = XrayCloudClient()
            client.authenticate()
            st.session_state.wiz_xray_client = client
        except Exception as e:
            print(f"[WIZ] Xray not available: {e}")
            st.session_state.wiz_xray_client = None
    return st.session_state.wiz_xray_client


def _get_stories_for_feature(project_key, feature_key):
    """Returns the list of user stories to show for the selected feature (epic).

    Checks ChromaDB first for stories already tagged with this epic_key
    (stored there on a previous visit). If none are found, fetches stories
    live from Jira under that epic, stores them in ChromaDB tagged with the
    epic_key, then returns them. Cached per-feature in session state to
    avoid redundant Jira/ChromaDB calls within the same session.

    For each story, any test cases already linked to it in Xray are also
    fetched and stored in ChromaDB (if not already stored), so opening a
    feature populates both its stories and their existing test cases.
    """
    if 'wiz_stories_by_feature' not in st.session_state:
        st.session_state.wiz_stories_by_feature = {}

    if 'wiz_stories_synced' not in st.session_state:
        st.session_state.wiz_stories_synced = set()

    cache = st.session_state.wiz_stories_by_feature
    if feature_key in cache:
        cached_stories = cache[feature_key]
        # Re-sync each story's linked test-case count from ChromaDB/Xray only
        # the first time this feature's stories are viewed in this session
        # (not on every rerun/story click - that was re-authenticating Xray
        # and re-querying ChromaDB for every story on every click, which was
        # the main cause of the slow "select story" experience). This still
        # keeps the "story preview" panel accurate for the common case (test
        # cases fetched/stored before this feature was opened). A full refresh
        # Also force a resync if any cached story predates the ai_tests/jira_tests
        # split (e.g. cached by an earlier app version in this same session) -
        # otherwise it would be stuck showing 0/0 until the step is re-entered,
        # even though "synced" was already marked true.
        # NOTE: This only re-syncs counts already stored in ChromaDB (fast,
        # local reads) - it deliberately does NOT call out to Xray for every
        # story here. Xray test-detail fetching for a story is deferred until
        # that specific story is actually opened/selected (see
        # `_ensure_story_tests_synced`), so opening the Select Story step
        # doesn't trigger N Xray lookups up front.
        needs_split_backfill = any('ai_tests' not in s for s in cached_stories)
        if feature_key not in st.session_state.wiz_stories_synced or needs_split_backfill:
            try:
                chroma = _get_chroma()
                for s in cached_stories:
                    story_key = s.get("id", "")
                    if not story_key:
                        continue
                    try:
                        test_cases = chroma.get_test_cases_by_story(story_key)
                        s["tests"] = len(test_cases)
                        s["ai_tests"], s["jira_tests"] = _split_test_counts(test_cases)
                    except Exception:
                        pass
            except Exception:
                pass
            st.session_state.wiz_stories_synced.add(feature_key)
        return cached_stories

    stories = []
    try:
        chroma = _get_chroma()

        stored_stories = chroma.get_stories_by_epic(feature_key)
        # Treat cache as stale if any story is missing a real status (older
        # cache entries predate capturing status/priority/assignee from Jira) -
        # fall through to a live re-fetch instead of showing an incorrect default.
        # Only treat cached entries with a known Story/Bug type as valid Stories;
        # entries with any other (or missing) issue_type are excluded and force
        # a fresh Jira fetch so previously-cached non-Story/Bug items don't leak in.
        stored_stories = [
            s for s in stored_stories if _is_story_or_bug_type(s.get('issue_type', ''))
        ]
        cache_is_complete = stored_stories and all(s.get('status') for s in stored_stories)
        if cache_is_complete:
            # Xray test-detail fetching for each story is deferred until that
            # story is actually opened/selected (see `_ensure_story_tests_synced`)
            # instead of being done for every story in the epic up front.
            stories = [_story_meta_to_ui_dict(s, chroma=chroma) for s in stored_stories]
        else:
            jira_service = st.session_state.get('jira_service')
            if jira_service is None:
                # jira_service isn't set up yet in this session (e.g. right
                # after a page refresh). Fall back to showing the stale
                # cached stories (even if some are missing status/issue_type)
                # instead of caching an empty list for this feature, which
                # would otherwise make the whole story list vanish until the
                # feature's cache entry is cleared/refreshed again.
                stories = [_story_meta_to_ui_dict(s, chroma=chroma) for s in stored_stories]
                return stories
            if jira_service is not None:
                raw_stories = _filter_stories_and_bugs(jira_service.get_stories_in_epic(feature_key))
                for issue in raw_stories:
                    story_key = issue.get('key', '')
                    fields = issue.get('fields', {}) or {}
                    summary = fields.get('summary', story_key)
                    raw_description = jira_service._adf_to_markdown(fields.get('description', ''))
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
                    ac_items = _parse_ac_items(acceptance_criteria)
                    ac_list = [item["text"] for item in ac_items]
                    # Xray test-detail fetching for this story is deferred until
                    # the story is actually opened/selected (see
                    # `_ensure_story_tests_synced`) - only use whatever is
                    # already stored in ChromaDB from a previous visit here.
                    ai_tests, jira_tests = 0, 0
                    try:
                        ai_tests, jira_tests = _split_test_counts(
                            chroma.get_test_cases_by_story(story_key)
                        )
                    except Exception:
                        pass
                    stories.append({
                        "id": story_key,
                        "title": summary,
                        "status": status,
                        "in_db": True,
                        "tests": ai_tests + jira_tests,
                        "ai_tests": ai_tests,
                        "jira_tests": jira_tests,
                        "ac": ac_list,
                        "ac_items": ac_items,
                        "description": description,
                        "priority": priority,
                        "assignee": assignee,
                        "issue_type": issue_type,
                        "labels": labels,
                    })
    except Exception:
        stories = []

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
    .wiz-ac-item { font-size:13px; color:#172b4d; line-height:1.6; display:flex; align-items:flex-start; gap:6px; }
    .wiz-ac-box { font-size:14px; line-height:1.6; }
    .wiz-selected-bar { background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:12px 16px; margin-bottom:18px; display:flex; justify-content:space-between; align-items:center; }
    .wiz-bottom-bar {
        display:flex; justify-content:space-between; align-items:center;
        background:#ffffff; padding:14px 3rem;
    }
    div[data-testid="stBottomBlockContainer"] {
        padding-top:0.5rem !important;
        padding-bottom:0.5rem !important;
        min-height:unset !important;
    }
    div[data-testid="stBottom"] > div {
        min-height:unset !important;
    }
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
            '<div class="wiz-side-logo">AI Test Case Generator</div>',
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
        if st.button("Generation history", key="nav_generation_history", use_container_width=True,
                     type="primary" if current_view == 'history' else "secondary"):
            st.session_state.wiz_view = 'history'
            st.rerun()
        if st.button("Generate from story ID", key="nav_manual_story", use_container_width=True,
                     type="primary" if current_view == 'manual_story' else "secondary"):
            st.session_state.wiz_view = 'manual_story'
            st.session_state.wiz_manual_substep = 'entry'
            st.rerun()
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
        'manual_story': "Generate from story ID",
    }
    crumb_label = crumb_map.get(view, "Test case generator")
    jira_status = '<span class="wiz-jira-pill">Jira connected</span>' if is_connected else '<span style="color:#dc2626;font-weight:600;">Jira disconnected</span>'
    st.markdown(
        f'<div class="wiz-topbar">'
        f'<div class="wiz-breadcrumb">Workspace &nbsp;/&nbsp; <b>{crumb_label}</b></div>'
        f'<div class="wiz-topright">{jira_status}</div>'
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
    if 'wiz_generation_history' not in st.session_state:
        st.session_state.wiz_generation_history = []

    if 'wiz_manual_substep' not in st.session_state:
        st.session_state.wiz_manual_substep = 'entry'

    if 'wiz_last_rendered_step' not in st.session_state:
        st.session_state.wiz_last_rendered_step = None
    if 'wiz_pending_generate' not in st.session_state:
        st.session_state.wiz_pending_generate = False
    if 'wiz_pending_view_existing' not in st.session_state:
        st.session_state.wiz_pending_view_existing = None

    if st.session_state.get('wiz_pending_view_existing'):
        # Load the existing-tests library and show the full-page overlay here
        # (outside the dialog's own stacking context) instead of from inside
        # the popup's button handler - a `position:fixed` overlay rendered
        # inside st.dialog's modal only covers the dialog box, not the full
        # page, because the dialog wrapper establishes its own containing
        # block (e.g. via a CSS transform), which position:fixed is scoped to.
        story_id = st.session_state.wiz_pending_view_existing
        st.session_state.wiz_pending_view_existing = None
        with _page_loading_overlay("Loading existing test cases..."):
            st.session_state.wiz_library_tests_cache = _get_existing_tests_for_library(story_id)
            st.session_state.wiz_library_tests_cache_story = story_id
        st.session_state.wiz_view = 'library'
        st.rerun()

    if st.session_state.wiz_view == 'library':
        _render_test_case_library()
    elif st.session_state.wiz_view == 'overview':
        _render_overview()
    elif st.session_state.wiz_view == 'history':
        _render_generation_history()
    elif st.session_state.wiz_view == 'manual_story':
        _render_manual_story_section()
    else:
        step = st.session_state.wiz_step

        # Run deferred generation (triggered from one of the "Check & generate"
        # popups) on a clean rerun, after the popup has already been closed.
        # Running it inline from inside the popup's own render call left the
        # popup's backdrop/card markup lingering faded behind the loading
        # overlay instead of showing a clean full-page loader.
        if st.session_state.get('wiz_pending_generate'):
            st.session_state.wiz_pending_generate = False
            proj, feat, story = _current_story()
            _run_generation_with_overlay(proj, feat, story)
            st.rerun()

        st.session_state.wiz_last_rendered_step = step
        if step == 0:
            _render_select_project()
        elif step == 1:
            _render_select_feature()
        elif step == 2:
            if st.session_state.wiz_substep == 'confidence':
                _render_confidence_gate(*_current_story())
            else:
                _render_select_story()
        else:
            _render_review_test_cases()

        # The "Check & generate" button on the story-selection screen only sets
        # st.session_state.wiz_dialog - the actual dialog must be rendered here,
        # in the wizard dispatcher, regardless of which step is active. It was
        # previously only wired up inside _render_generation_history(), which
        # is never shown while wiz_view == 'wizard', so clicking the button
        # appeared to do nothing.
        if st.session_state.wiz_dialog == 'fetch_from_jira':
            _dialog_fetch_from_jira()
        elif st.session_state.wiz_dialog == 'story_available':
            _dialog_story_available()
        elif st.session_state.wiz_dialog == 'tests_exist':
            _dialog_tests_exist()


def _render_overview():
    st.markdown('<div class="wiz-kicker">Workspace</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Overview</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-subtitle">A snapshot of your projects, coverage, and recent activity.</div>', unsafe_allow_html=True)

    try:
        from chroma_storage import ChromaTestCaseStorage
        chroma = ChromaTestCaseStorage()
        stories_tracked = chroma.stories.count()
        test_cases_in_library = chroma.test_cases.count()
    except Exception as e:
        print(f"[WIZ] Failed to load overview statistics from ChromaDB: {e}")
        stories_tracked = 0
        test_cases_in_library = 0

    cols = st.columns(3)
    stats = [
        ("Projects", str(len(_get_projects()))),
        ("Test cases in library", str(test_cases_in_library)),
        ("Stories tracked", str(stories_tracked)),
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

    history = list(reversed(st.session_state.get('wiz_generation_history', [])))

    if not history:
        st.caption("No test cases have been generated and saved yet. "
                   "Once you approve and save test cases for a story, they'll show up here.")
    else:
        for entry in history:
            with st.container(border=True):
                c1, c2, c3 = st.columns([3, 1.5, 1.5])
                with c1:
                    st.markdown(
                        f'<div class="wiz-card-title">{entry["story_id"]} &middot; {entry["title"]}</div>'
                        f'<div class="wiz-meta">Generated by {entry["author"]}</div>',
                        unsafe_allow_html=True
                    )
                with c2:
                    st.markdown(f'<div class="wiz-meta">{entry["date"]}</div>', unsafe_allow_html=True)
                with c3:
                    st.markdown(
                        f'<span class="wiz-badge badge-grey">Approved - Version {entry["version"]}</span>',
                        unsafe_allow_html=True
                    )

    st.markdown('<div class="wiz-divider"></div>', unsafe_allow_html=True)
    if st.button("Back to test case generator", key="history_back_to_wizard"):
        st.session_state.wiz_view = 'wizard'
        st.rerun()


def _render_project_card(proj, key_prefix):
    """Renders one project selection card (title + favorite star + select
    button). Shared by the Favorites, Recently used, and full project grids
    so all three stay visually/behaviorally consistent. `key_prefix` keeps
    Streamlit widget keys unique across the different grids a project might
    appear in simultaneously (e.g. a project can be both a favorite and in
    the full list)."""
    selected = st.session_state.wiz_project == proj['key']
    is_favorite = proj['key'] in st.session_state.wiz_favorite_projects
    with st.container(border=True):
        title_col, star_col = st.columns([5, 1])
        with title_col:
            title = f"{proj['name']}" + ("  ✓" if selected else "")
            st.markdown(f'<div class="wiz-card-title">{title}</div>', unsafe_allow_html=True)
        with star_col:
            if st.button("★" if is_favorite else "☆", key=f"{key_prefix}_fav_{proj['key']}",
                         help="Remove from favorites" if is_favorite else "Add to favorites"):
                _toggle_favorite_project(proj['key'])
                st.rerun()
        st.markdown(f'<div class="wiz-card-sub">Jira project &middot; {proj["key"]}</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="wiz-meta" style="display:flex;justify-content:space-between;margin-top:6px;">'
            f'<span>{proj["updated"]}</span><span style="color:#16a34a;font-weight:600;">Synced</span></div>',
            unsafe_allow_html=True
        )
        if st.button("Select" if not selected else "Selected", key=f"{key_prefix}_select_{proj['key']}",
                     type="primary" if selected else "secondary", use_container_width=True):
            st.session_state.wiz_project = proj['key']
            _record_recent_project(proj['key'])
            st.rerun()


def _render_project_grid(projects, key_prefix, columns=3):
    cols = st.columns(columns)
    for i, proj in enumerate(projects):
        with cols[i % columns]:
            _render_project_card(proj, key_prefix)


def _render_select_project():
    _ensure_prefs_loaded()

    st.markdown('<div class="wiz-kicker">AI-powered quality assurance</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Better test coverage starts here.</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-subtitle">Turn user stories into structured, review-ready test cases. Start by selecting a project.</div>', unsafe_allow_html=True)
    _render_stepper(0)

    query = st.text_input("Search projects", placeholder="Search projects by name or key...",
                           label_visibility="collapsed", key="wiz_project_search")

    if st.session_state.get('wiz_live_projects') is None:
        with _page_loading_overlay("Loading projects from Jira..."):
            all_projects = _get_projects()
    else:
        all_projects = _get_projects()

    with st.bottom:
        st.markdown('<div class="wiz-bottom-bar">', unsafe_allow_html=True)
        left, right = st.columns([3, 1])
        with left:
            if st.session_state.wiz_project:
                proj = next(p for p in all_projects if p['key'] == st.session_state.wiz_project)
                st.markdown(f"**{proj['name']} selected**")
            else:
                st.caption("Select a project to continue")
        with right:
            if st.button("Continue to epics", type="primary", use_container_width=True,
                          disabled=not st.session_state.wiz_project, key="wiz_continue_to_features"):
                st.session_state.wiz_step = 1
                st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)

    # Favorite projects are shown as a quick-pick strip above the full
    # project list, so the user doesn't have to search/scroll to get back
    # to a project they work with often.
    projects_by_key = {p['key']: p for p in all_projects}
    favorite_projects = [projects_by_key[k] for k in st.session_state.wiz_favorite_projects if k in projects_by_key]

    if favorite_projects:
        st.markdown("**&#9733; Favorites**", unsafe_allow_html=True)
        _render_project_grid(favorite_projects, key_prefix="wiz_fav_grid")
        st.markdown('<div class="wiz-divider"></div>', unsafe_allow_html=True)

    proj_label_col, proj_count_col = st.columns([3, 2])
    with proj_label_col:
        st.markdown("**Select a project**")
    with proj_count_col:
        st.markdown(
            f'<div style="text-align:right;color:#000;font-size:1rem;font-weight:600;">Total Projects: '
            f'<span style="color:#16a34a;font-weight:700;">{len(all_projects)}</span></div>',
            unsafe_allow_html=True
        )

    projects = [p for p in all_projects if query.lower() in p['name'].lower() or query.lower() in p['key'].lower()] if query else all_projects

    _render_project_grid(projects, key_prefix="wiz_proj")


def _render_select_feature():
    proj = next(p for p in _get_projects() if p['key'] == st.session_state.wiz_project)
    if 'wiz_features_by_project' not in st.session_state or proj['key'] not in st.session_state.wiz_features_by_project:
        with _page_loading_overlay(f"Loading epics for {proj['name']}..."):
            features = _get_features_for_project(proj['key'])
    else:
        features = _get_features_for_project(proj['key'])

    st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Choose an epic</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-subtitle">Focus your test coverage on an epic within your selected project.</div>', unsafe_allow_html=True)
    _render_stepper(1)

    st.markdown(
        f'<div class="wiz-meta">SELECTED PROJECT</div>'
        f'<div class="wiz-card-title">{proj["name"]}</div>'
        f'<div class="wiz-meta">{len(features)} epics &middot; {sum(f.get("stories", 0) for f in features)} stories</div>',
        unsafe_allow_html=True
    )

    with st.bottom:
        st.markdown('<div class="wiz-bottom-bar">', unsafe_allow_html=True)
        left, back_col, right = st.columns([3, 1, 1])
        with left:
            if st.session_state.wiz_feature:
                feat = next(f for f in features if f['key'] == st.session_state.wiz_feature)
                st.markdown(f"**{feat['name']} &middot; {feat['stories']} stories**")
            else:
                st.caption("Select an epic to continue")
        with back_col:
            if st.button("Back to projects", use_container_width=True, key="wiz_back_to_projects"):
                st.session_state.wiz_step = 0
                st.rerun()
        with right:
            if st.button("Continue to stories", type="primary", use_container_width=True,
                          disabled=not st.session_state.wiz_feature, key="wiz_continue_to_stories"):
                st.session_state.wiz_step = 2
                # Clear any leftover dialog/story selection from a previous visit to
                # this step (e.g. for a different feature) so a stale dialog from
                # before doesn't pop back up immediately on this fresh visit.
                st.session_state.wiz_dialog = None
                st.session_state.wiz_story = None
                st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)

    query = st.text_input("Search epics", placeholder="Search by epic ID or title...",
                           label_visibility="collapsed", key="wiz_feature_search")

    feat_title_col, feat_count_col = st.columns([3, 2])
    with feat_title_col:
        st.markdown("**Select an epic**")
    with feat_count_col:
        st.markdown(
            f'<div style="text-align:right;color:#000;font-size:1rem;font-weight:600;">Total Epics: '
            f'<span style="color:#16a34a;font-weight:700;">{len(features)}</span></div>',
            unsafe_allow_html=True
        )
    filtered = [f for f in features if query.lower() in f['key'].lower() or query.lower() in f['name'].lower()] if query else features

    for feat in filtered:
        with st.container(border=True):
            c1, c2, c3, c5 = st.columns([5, 1.7, 1.5, 1.3])
            with c1:
                st.markdown(
                    f'<div class="wiz-card-title">{feat["key"]} &middot; {feat["name"]}</div>',
                    unsafe_allow_html=True
                )
            with c2:
                st.markdown(f'<div class="wiz-meta">{feat["stories"]} stories</div>', unsafe_allow_html=True)
            with c3:
                st.markdown(_status_badge(feat['status']), unsafe_allow_html=True)
            with c5:
                if st.button("Select", key=f"wiz_feat_{feat['key']}", use_container_width=True,
                             type="primary" if st.session_state.wiz_feature == feat['key'] else "secondary"):
                    st.session_state.wiz_feature = feat['key']
                    print(f"Selected feature: {feat['key']} - {feat['name']}")
                    st.rerun()


def _render_select_story():
    proj = next(p for p in _get_projects() if p['key'] == st.session_state.wiz_project)
    feat = next(f for f in _get_features_for_project(proj['key']) if f['key'] == st.session_state.wiz_feature)
    with _page_loading_overlay(f"Loading stories for {feat['name']}..."):
        stories = _get_stories_for_feature(proj['key'], feat['key'])

    st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Select a user story</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-subtitle">Choose a story to check its requirements and existing test cases in the database.</div>', unsafe_allow_html=True)
    _render_stepper(2)

    with st.bottom:
        st.markdown('<div class="wiz-bottom-bar">', unsafe_allow_html=True)
        left, back_col, right = st.columns([3.5, 1, 1])
        with left:
            if st.session_state.wiz_story:
                st.markdown(f"**{st.session_state.wiz_story} selected**")
            else:
                st.caption("Select a story to continue")
        with back_col:
            if st.button("Back to epics", use_container_width=True, key="wiz_back_to_epics"):
                st.session_state.wiz_step = 1
                st.session_state.wiz_dialog = None
                st.rerun()
        with right:
            if st.button("Check & generate", type="primary", use_container_width=True,
                          disabled=not st.session_state.wiz_story, key="wiz_check_and_generate"):
                # Xray-linked test info for the selected story is only fetched
                # now (not when the story was merely selected), so clicking
                # "Select" on a story stays instant.
                with _page_loading_overlay("Checking for existing test cases..."):
                    _ensure_story_tests_synced(feat['key'], proj['key'], st.session_state.wiz_story)
                sel_story = next(s for s in stories if s['id'] == st.session_state.wiz_story)
                if not sel_story['in_db']:
                    st.session_state.wiz_dialog = 'fetch_from_jira'
                elif sel_story['tests'] == 0:
                    st.session_state.wiz_dialog = 'story_available'
                else:
                    st.session_state.wiz_dialog = 'tests_exist'
                st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)

    proj_col, feat_col = st.columns(2)
    with proj_col:
        st.caption("PROJECT")
        st.markdown(f"**{proj['name']}**")
    with feat_col:
        st.caption("EPIC")
        st.markdown(f"**{feat['key']} - {feat['name'].strip(' *')}**")

    query = st.text_input("Search stories", placeholder="Search by story ID or title...",
                           label_visibility="collapsed", key="wiz_story_search")

    story_title_row_col, story_count_row_col = st.columns([3, 2])
    with story_title_row_col:
        st.markdown(
            '<div style="font-weight:600;font-size:1rem;height:22px;">Select a story</div>',
            unsafe_allow_html=True
        )
    with story_count_row_col:
        st.markdown(
            f'<div style="text-align:right;color:#000;font-size:1rem;font-weight:600;height:22px;">Total Stories: '
            f'<span style="color:#16a34a;font-weight:700;">{len(stories)}</span></div>',
            unsafe_allow_html=True
        )

    st.markdown('<div style="height:14px;"></div>', unsafe_allow_html=True)

    list_col, preview_col = st.columns([3, 2])

    with list_col:
        filtered = [s for s in stories if query.lower() in s['id'].lower() or query.lower() in s['title'].lower()] if query else stories

        for story in filtered:
            is_selected = st.session_state.wiz_story == story['id']
            label = f'{story["id"]} - {story["title"]}'
            if st.button(label, key=f"wiz_story_row_{story['id']}", use_container_width=True,
                         type="primary" if is_selected else "secondary"):
                st.session_state.wiz_story = story['id']
                print(f"Selected story: {story['id']} - {story['title']}")
                # Sync Jira/Xray-linked test counts for this story right away
                # (under a loader) so the preview panel on the right shows the
                # real "X test case(s) linked in Jira / Y generated by AI"
                # counts immediately, instead of a stale 0/0 until "Check &
                # generate" is clicked later.
                with _page_loading_overlay("Checking for existing test cases..."):
                    _ensure_story_tests_synced(feat['key'], proj['key'], story['id'])
                st.rerun()

    with preview_col:
        st.markdown(
            '<div class="wiz-section-heading" style="display:flex;align-items:center;height:22px;margin-bottom:0;">STORY PREVIEW</div>',
            unsafe_allow_html=True
        )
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
                ac_items = story.get('ac_items') or [{"text": t, "depth": 0, "checked": False} for t in story.get('ac', [])]
                if ac_items:
                    rows = []
                    for item in ac_items:
                        indent_px = item.get("depth", 0) * 22
                        box = "&#9745;" if item.get("checked") else "&#9744;"
                        text = item.get("text", "")
                        rows.append(
                            f'<div class="wiz-ac-item" style="margin-left:{indent_px}px;">'
                            f'<span class="wiz-ac-box">{box}</span> {text}</div>'
                        )
                    st.markdown("".join(rows), unsafe_allow_html=True)
                else:
                    st.caption("No acceptance criteria available.")

                st.markdown('<div class="wiz-divider"></div>', unsafe_allow_html=True)
                if story.get('in_db'):
                    jira_tests = story.get('jira_tests', 0)
                    ai_tests = story.get('ai_tests', 0)
                    st.markdown(
                        f'<div class="wiz-meta-dark">{jira_tests} test case(s) linked in Jira</div>'
                        f'<div class="wiz-meta-dark">{ai_tests} test case(s) generated by AI (in ChromaDB)</div>',
                        unsafe_allow_html=True
                    )
                st.caption("Database - synced" if story['in_db'] else "Not yet imported")
        else:
            st.caption("Select a story on the left to preview its details here.")


# A story is treated as "low context" when its description and acceptance
# criteria are both too thin to reliably infer behavior from. This is only
# used for display context; every story (low-context or not) now goes
# through the confidence gate below.
LOW_CONTEXT_MIN_DESCRIPTION_WORDS = 15
LOW_CONTEXT_MIN_AC_WORDS = 10
MAX_CLARIFYING_QUESTIONS = 3

# Confidence-score gate shown before generation for EVERY story: an AI
# assessment of how completely the story (+ any clarification answers) covers
# the 5 testing-relevant categories.
#   - At/above CONFIDENCE_AUTO_THRESHOLD: generate automatically, showing the
#     confidence score.
#   - Below it: show the score and ask the user to answer all the clarifying
#     questions at once, then re-check confidence. This repeats for up to
#     MAX_CONFIDENCE_ROUNDS rounds, after which test cases are generated
#     regardless of the score.
CONFIDENCE_AUTO_THRESHOLD = 90
MAX_CONFIDENCE_ROUNDS = 2

# Human-readable labels for the testing-relevant gap categories the AI tags
# each clarifying question with, shown as a small badge above the question so
# the user knows *why* it's being asked instead of it feeling like a generic
# form field.
_CLARIFY_CATEGORY_LABELS = {
    'functional_behavior': 'Functional behavior',
    'negative_error': 'Negative / error handling',
    'boundary_validation': 'Boundary & validation rules',
    'roles_permissions': 'Roles & permissions',
    'integration_dependency': 'Integration & dependencies',
}


def _is_low_context_story(story) -> bool:
    """Heuristic check for whether a story has too little description/AC to
    generate accurate test cases without asking clarifying questions first."""
    description = (story.get('description') or '').strip()
    ac_text = " ".join(story.get('ac', []) or []).strip() or (story.get('acceptance_criteria') or '').strip()
    return (
        len(description.split()) < LOW_CONTEXT_MIN_DESCRIPTION_WORDS
        and len(ac_text.split()) < LOW_CONTEXT_MIN_AC_WORDS
    )


_CONFIDENCE_STATE_KEYS = (
    'wiz_clarify_story', 'wiz_confidence_done_for', 'wiz_clarify_qa_history',
    'wiz_clarify_answers', 'wiz_confidence_round', 'wiz_confidence_questions',
    'wiz_confidence_questions_round', 'wiz_confidence_result', 'wiz_confidence_for',
    'wiz_confidence_result_round',
)


def _run_generation_with_overlay(proj, feat, story):
    """Runs AI test case generation synchronously behind a full-page spinner
    overlay, then lands directly on the review screen.

    Replaces the old step-by-step animated "generating" progress screen with
    a single simple page-spinner loading state.

    Every story first goes through the confidence gate (`_render_confidence_gate`),
    which checks the AI confidence score and - if it's below
    CONFIDENCE_AUTO_THRESHOLD - asks all clarifying questions at once, up to
    MAX_CONFIDENCE_ROUNDS times, before generation is allowed to proceed.
    """
    confidence_done_for = st.session_state.get('wiz_confidence_done_for')

    if confidence_done_for != story['id']:
        # Kick off (or continue) the confidence-gate flow instead of
        # generating immediately.
        st.session_state.wiz_clarify_story = story['id']
        st.session_state.wiz_clarify_qa_history = []
        st.session_state.wiz_clarify_answers = {}
        st.session_state.wiz_confidence_round = 0
        st.session_state.pop('wiz_confidence_questions', None)
        st.session_state.pop('wiz_confidence_questions_round', None)
        st.session_state.pop('wiz_confidence_result', None)
        st.session_state.pop('wiz_confidence_for', None)
        st.session_state.pop('wiz_confidence_result_round', None)
        st.session_state.wiz_substep = 'confidence'
        return

    clarifications = st.session_state.get('wiz_clarify_answers')

    with _page_loading_overlay("Generating your test cases... this usually takes less than a minute."):
        try:
            tests = _run_ai_generation(story, feat, proj['key'], num_test_cases=None, clarifications=clarifications)
            st.session_state.wiz_tests = tests
            st.session_state.wiz_tests_story = story['id']
            st.session_state.wiz_gen_error = None
        except Exception as e:
            import traceback
            print(f"[WIZ-GEN] Generation FAILED: {e}")
            traceback.print_exc()
            st.session_state.wiz_gen_error = str(e)

    # Clear confidence-gate state now that generation has run, so a future
    # "Regenerate" on a different (or the same, re-edited) story re-evaluates
    # confidence from scratch.
    for key in _CONFIDENCE_STATE_KEYS:
        st.session_state.pop(key, None)

    st.session_state.wiz_step = 3
    st.session_state.wiz_substep = 'review'
    st.session_state.wiz_just_generated = True


def _render_confidence_gate(proj, feat, story):
    """Checks the AI confidence score for every story before generation.

      - At/above CONFIDENCE_AUTO_THRESHOLD: generates automatically, showing
        the confidence score.
      - Below it: shows the confidence score and asks ALL clarifying
        questions at once (no per-question limit). After the user submits
        answers, confidence is re-checked. This repeats for up to
        MAX_CONFIDENCE_ROUNDS rounds, after which test cases are generated
        regardless of the score.
    """
    from ai_test_generator import AITestGenerator

    new_story = {
        'story_key': story['id'],
        'title': story['title'],
        'description': story.get('description', ''),
        'acceptance_criteria': "\n".join(story.get('ac', [])),
    }
    qa_history = st.session_state.get('wiz_clarify_qa_history', [])
    round_num = st.session_state.get('wiz_confidence_round', 0)

    if (st.session_state.get('wiz_confidence_for') != story['id']
            or st.session_state.get('wiz_confidence_result_round') != round_num):
        with _page_loading_overlay("Checking confidence..."):
            from chroma_storage import ChromaTestCaseStorage

            chroma = ChromaTestCaseStorage()
            try:
                epic_stories = [
                    s for s in (chroma.get_stories_by_epic(feat['key']) or [])
                    if s.get('story_key') != story['id']
                ]
            except Exception as e:
                print(f"[WIZ-CONFIDENCE] get_stories_by_epic failed: {e}")
                epic_stories = []
            try:
                epic_tests = chroma.get_test_cases_by_epic(feat['key']) or []
            except Exception as e:
                print(f"[WIZ-CONFIDENCE] get_test_cases_by_epic failed: {e}")
                epic_tests = []

            assessor = AITestGenerator()
            result = assessor.assess_story_confidence(new_story, qa_history, epic_stories, epic_tests)
        st.session_state.wiz_confidence_result = result
        st.session_state.wiz_confidence_for = story['id']
        st.session_state.wiz_confidence_result_round = round_num

    result = st.session_state.get('wiz_confidence_result') or {}

    if not result.get('success'):
        # Assessment itself failed - fail open rather than blocking the user.
        st.session_state.wiz_confidence_done_for = story['id']
        st.session_state.wiz_substep = 'generating'
        _run_generation_with_overlay(proj, feat, story)
        st.rerun()
        return

    overall = result.get('overall_confidence', 0)
    missing_details = result.get('missing_details') or []

    st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Confidence check</div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="wiz-meta-dark" style="font-weight:700;color:#2f6fed;font-size:18px;margin-bottom:8px;">'
        f'{story["id"]} - {story["title"]}</div>',
        unsafe_allow_html=True
    )
    st.progress(min(max(overall, 0), 100) / 100)
    st.caption(f"Confidence: {overall}%")

    reached_round_cap = round_num >= MAX_CONFIDENCE_ROUNDS

    if overall >= CONFIDENCE_AUTO_THRESHOLD:
        st.success(f"Confidence is {overall}% - generating test cases...")
        st.session_state.wiz_confidence_done_for = story['id']
        st.session_state.wiz_substep = 'generating'
        _run_generation_with_overlay(proj, feat, story)
        st.rerun()
        return

    if reached_round_cap:
        if missing_details:
            st.markdown(
                " ".join(f'<span class="wiz-badge badge-grey">{lbl}</span>' for lbl in missing_details),
                unsafe_allow_html=True
            )
        if result.get('reasoning'):
            st.caption(result['reasoning'])
        st.info(
            f"Reached the maximum of {MAX_CONFIDENCE_ROUNDS} question rounds - "
            f"confidence is {overall}%. Would you like to generate the test cases now?"
        )
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Generate test cases", type="primary", use_container_width=True, key="wiz_conf_cap_generate"):
                st.session_state.wiz_confidence_done_for = story['id']
                st.session_state.wiz_substep = 'generating'
                _run_generation_with_overlay(proj, feat, story)
                st.rerun()
        with col2:
            if st.button("Cancel and go back to story", use_container_width=True, key="wiz_confidence_cancel_cap"):
                for key in _CONFIDENCE_STATE_KEYS:
                    st.session_state.pop(key, None)
                st.session_state.wiz_substep = 'generating'
                st.rerun()
        return

    if missing_details:
        st.markdown(
            " ".join(f'<span class="wiz-badge badge-grey">{lbl}</span>' for lbl in missing_details),
            unsafe_allow_html=True
        )
    if result.get('reasoning'):
        st.caption(result['reasoning'])

    st.warning(
        f"Confidence is {overall}% (below {CONFIDENCE_AUTO_THRESHOLD}%). "
        f"Answer the questions below to improve it. Round {round_num + 1} of {MAX_CONFIDENCE_ROUNDS}."
    )

    if (st.session_state.get('wiz_confidence_questions_round') != round_num
            or 'wiz_confidence_questions' not in st.session_state):
        spinner_text = (
            "Analyzing the story, epic history, and test cases to find what's missing..."
            if round_num == 0 else
            "Analyzing the story, epic history, and your previous answers to find what's still missing..."
        )
        with _page_loading_overlay(spinner_text):
            from chroma_storage import ChromaTestCaseStorage

            chroma = ChromaTestCaseStorage()
            try:
                epic_stories = [
                    s for s in (chroma.get_stories_by_epic(feat['key']) or [])
                    if s.get('story_key') != story['id']
                ]
            except Exception as e:
                print(f"[WIZ-CONFIDENCE] get_stories_by_epic failed: {e}")
                epic_stories = []
            try:
                epic_tests = chroma.get_test_cases_by_epic(feat['key']) or []
            except Exception as e:
                print(f"[WIZ-CONFIDENCE] get_test_cases_by_epic failed: {e}")
                epic_tests = []

            clarifier = AITestGenerator()
            all_q_result = clarifier.generate_all_clarifying_questions(
                new_story, epic_stories, epic_tests, previous_qa=qa_history or None,
                missing_details=missing_details or None
            )
        if not all_q_result.get('success'):
            print(f"[WIZ-CONFIDENCE] generate_all_clarifying_questions failed: {all_q_result.get('error')}")
        st.session_state.wiz_confidence_questions = all_q_result.get('questions', []) if all_q_result.get('success') else []
        st.session_state.wiz_confidence_questions_failed = not all_q_result.get('success')
        st.session_state.wiz_confidence_questions_error = all_q_result.get('error', '') if not all_q_result.get('success') else ''
        st.session_state.wiz_confidence_questions_round = round_num

    questions = st.session_state.get('wiz_confidence_questions') or []

    if st.session_state.get('wiz_confidence_questions_failed'):
        err = st.session_state.get('wiz_confidence_questions_error') or 'Unknown error'
        st.error(f"Couldn't generate clarifying questions (AI call failed: {err}). Please retry.")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Retry", type="primary", key="wiz_conf_questions_retry"):
                st.session_state.pop('wiz_confidence_questions', None)
                st.session_state.pop('wiz_confidence_questions_round', None)
                st.rerun()
        with col2:
            if st.button("Generate test cases anyway", key="wiz_conf_questions_fail_generate"):
                st.session_state.wiz_confidence_done_for = story['id']
                st.session_state.wiz_substep = 'generating'
                _run_generation_with_overlay(proj, feat, story)
                st.rerun()
        return

    if not questions:
        # No further gaps the AI can turn into a question - nothing more to
        # ask. Show the score and let the user trigger generation themselves.
        st.info(f"No more clarifying questions - confidence is {overall}%. You can generate the test cases now.")
        if st.button("Generate test cases", type="primary", key="wiz_conf_no_more_questions_generate"):
            st.session_state.wiz_confidence_done_for = story['id']
            st.session_state.wiz_substep = 'generating'
            _run_generation_with_overlay(proj, feat, story)
            st.rerun()
        if st.button("Cancel and go back to story", key="wiz_confidence_cancel_no_q"):
            for key in _CONFIDENCE_STATE_KEYS:
                st.session_state.pop(key, None)
            st.session_state.wiz_substep = 'generating'
            st.rerun()
        return

    with st.form(f"wiz_confidence_bulk_form_{round_num}"):
        answers_by_idx = {}
        for idx, question_item in enumerate(questions):
            question_text = question_item.get('question', '')
            options = [o for o in (question_item.get('options') or []) if o.strip().lower() not in ('other', 'others')]

            with st.container(border=True):
                if question_item.get('reasoning'):
                    st.caption(question_item['reasoning'])
                st.markdown(f"**{idx + 1}. {question_text}**")

                checked_options = []
                if options:
                    st.caption("Check all that apply, or type your own answer below")
                    for opt_i, opt in enumerate(options):
                        if st.checkbox(opt, key=f"wiz_conf_bulk_opt_{round_num}_{idx}_{opt_i}"):
                            checked_options.append(opt)
                answer = st.text_input(
                    "Your own answer (optional)" if options else "Your answer",
                    key=f"wiz_conf_bulk_input_{round_num}_{idx}"
                )
                answers_by_idx[idx] = (question_text, checked_options, answer)

        col1, col2 = st.columns(2)
        with col1:
            submit_clicked = st.form_submit_button(
                "Submit answers & re-check confidence", type="primary", use_container_width=True
            )
        with col2:
            skip_all_clicked = st.form_submit_button("Skip & generate now", use_container_width=True)

    if submit_clicked:
        new_qa = []
        for idx, (question_text, checked_options, answer) in answers_by_idx.items():
            parts = []
            if checked_options:
                parts.append(", ".join(checked_options))
            if answer and answer.strip():
                parts.append(answer.strip())
            final_answer = "; ".join(parts) if parts else ""
            new_qa.append({'question': question_text, 'answer': final_answer})
        st.session_state.wiz_clarify_qa_history = qa_history + new_qa
        clarify_answers = dict(st.session_state.get('wiz_clarify_answers') or {})
        for item in new_qa:
            if item['answer']:
                clarify_answers[item['question']] = item['answer']
        st.session_state.wiz_clarify_answers = clarify_answers
        st.session_state.wiz_confidence_round = round_num + 1
        st.rerun()

    if skip_all_clicked:
        st.session_state.wiz_confidence_done_for = story['id']
        st.session_state.wiz_substep = 'generating'
        _run_generation_with_overlay(proj, feat, story)
        st.rerun()

    if st.button("Cancel and go back to story", key="wiz_confidence_cancel"):
        for key in _CONFIDENCE_STATE_KEYS:
            st.session_state.pop(key, None)
        st.session_state.wiz_substep = 'generating'
        st.rerun()


def _current_story():
    proj = next(p for p in _get_projects() if p['key'] == st.session_state.wiz_project)
    feat = next(f for f in _get_features_for_project(proj['key']) if f['key'] == st.session_state.wiz_feature)
    story = next(s for s in _get_stories_for_feature(proj['key'], feat['key']) if s['id'] == st.session_state.wiz_story)
    return proj, feat, story


@st.dialog("Get latest updates from Jira")
def _dialog_fetch_from_jira():
    proj, feat, story = _current_story()
    st.markdown("#### Get latest updates from Jira")
    st.caption(
        "Story details not found in the database. Get the latest updates from Jira and generate "
        "test cases using this story and related stories in the same epic?"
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
        if st.button("Get latest updates & Generate", type="primary", use_container_width=True, key="dlg_fetch_go"):
            st.session_state.wiz_dialog = None
            st.session_state.wiz_pending_generate = True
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
            st.session_state.wiz_pending_generate = True
            st.rerun()


@st.dialog("Test cases already exist")
def _dialog_tests_exist():
    proj, feat, story = _current_story()
    st.markdown("#### Test cases already exist")
    st.caption("Test cases already exist. Do you want to override them and generate new test cases?")
    jira_tests = story.get("jira_tests", 0)
    ai_tests = story.get("ai_tests", story.get("tests", 0))
    st.markdown(
        f'<div class="wiz-dialog-card">'
        f'<div class="wiz-dialog-breadcrumb">{proj["name"]} / {feat["name"]}</div>'
        f'<div class="wiz-card-title">{story["id"]} - {story["title"]}</div>'
        f'<div class="wiz-meta">{jira_tests} test case(s) linked in Jira &nbsp;|&nbsp; '
        f'{ai_tests} test case(s) generated by AI (in ChromaDB)</div>'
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
            st.session_state.wiz_pending_view_existing = story['id']
            st.rerun()
    with c3:
        if st.button("Override & Regenerate", type="primary", use_container_width=True, key="dlg_exist_override"):
            st.session_state.wiz_dialog = None
            st.session_state.wiz_pending_generate = True
            st.rerun()


def _selector_pill_row():
    proj, feat, story = _current_story()
    c1, c2, c3 = st.columns(3)
    with c1:
        st.caption("PROJECT")
        st.markdown(f"**{proj['name']}**")
    with c2:
        st.caption("EPIC")
        st.markdown(f"**{feat['key']} - {feat['name'].strip(' *')}**")
    with c3:
        st.caption("STORY")
        st.markdown(f"**{story['id']} - {story['title']}**")


def _run_ai_generation(story, feat, project_key, num_test_cases=None, clarifications=None):
    """Generate real test cases via Azure OpenAI (AITestGenerator), using all
    stories/test cases already stored under this feature (epic) as context -
    same approach used in the main app's "Based on Feature Table" method.

    clarifications: optional dict mapping clarifying question -> user's answer,
    collected via the low-context clarifying-questions flow (see
    `_is_low_context_story` / `_render_clarify_questions`) and used to resolve
    ambiguity before generation.

    Returns a list of dicts shaped for the review screen (`_render_review_test_cases`):
    id, title, priority, type, preconditions, steps, test_data, expected.
    """
    from ai_test_generator import AITestGenerator
    from chroma_storage import ChromaTestCaseStorage

    print(f"[WIZ-GEN] Starting AI generation for story={story.get('id')} feature={feat.get('key')} project={project_key}")

    chroma = ChromaTestCaseStorage()

    new_story = {
        'story_key': story['id'],
        'title': story['title'],
        'description': story.get('description', ''),
        'acceptance_criteria': "\n".join(story.get('ac', [])),
    }

    try:
        feature_stories = chroma.get_stories_by_epic(feat['key'])
    except Exception as e:
        print(f"[WIZ-GEN] get_stories_by_epic failed: {e}")
        feature_stories = []
    try:
        feature_tests = chroma.get_test_cases_by_epic(feat['key'])
    except Exception as e:
        print(f"[WIZ-GEN] get_test_cases_by_epic failed: {e}")
        feature_tests = []

    print(f"[WIZ-GEN] Context: {len(feature_stories)} similar stories, {len(feature_tests)} similar test cases. "
          f"Calling AITestGenerator.generate_test_cases()...")

    ai_generator = AITestGenerator()
    gen_result = ai_generator.generate_test_cases(
        new_story=new_story,
        similar_stories=feature_stories,
        similar_test_cases=feature_tests,
        num_test_cases=num_test_cases,
        use_full_context=True,
        clarifications=clarifications,
    )

    print(f"[WIZ-GEN] AITestGenerator returned success={gen_result.get('success')}, "
          f"num_test_cases={len(gen_result.get('test_cases', []) or [])}, error={gen_result.get('error')}")

    return _tests_from_gen_result(gen_result, story['id'])


def _tests_from_gen_result(gen_result, story_id):
    """Shared parsing of an AITestGenerator.generate_test_cases() result into
    the list-of-dicts shape the review screens expect (id, title, priority,
    type, preconditions, steps, steps_raw, test_data, expected). Raises
    RuntimeError if generation failed. Used by both epic-based generation
    (`_run_ai_generation`) and the standalone manual-story flow
    (`_run_manual_ai_generation`)."""
    if not gen_result.get('success'):
        raise RuntimeError(gen_result.get('error', 'Unknown error generating test cases'))

    tests = []
    for idx, tc in enumerate(gen_result.get('test_cases', []), 1):
        steps = tc.get('steps', []) or []
        steps_lines = [f"{s.get('Step', i + 1)}. {s.get('Action', '')}" for i, s in enumerate(steps)]
        data_lines = [s.get('Data', '') for s in steps if s.get('Data')]
        expected_lines = [s.get('Expected Result', '') for s in steps if s.get('Expected Result')]
        tests.append({
            "id": f"{story_id}_TC{idx:03d}",
            "title": tc.get('title', f'Test Case {idx}'),
            "priority": "Medium",
            "type": "Functional",
            "preconditions": "",
            "steps": "\n".join(steps_lines),
            "steps_raw": steps,
            "test_data": "; ".join(data_lines),
            "expected": "\n".join(expected_lines),
        })
    return tests


def _run_manual_ai_generation(new_story, num_test_cases=None, clarifications=None):
    """Generate test cases for a manually-entered story that isn't linked to
    any Jira epic/story. Uses ChromaDB vector search across all previously
    stored stories (not scoped to a project/epic) to pull in similar
    stories/test cases as few-shot context, same RAG approach as the main
    app's "Based on Similar Stories" method.
    """
    from ai_test_generator import AITestGenerator
    from chroma_storage import ChromaTestCaseStorage

    print(f"[WIZ-GEN] Starting manual AI generation for ad-hoc story '{new_story.get('title')}'")

    chroma = ChromaTestCaseStorage()
    query = f"{new_story.get('title', '')} {new_story.get('description', '')}".strip()

    try:
        similar_stories = chroma.search_similar_stories(query, n_results=5) if query else []
    except Exception as e:
        print(f"[WIZ-GEN] search_similar_stories failed: {e}")
        similar_stories = []

    similar_test_cases = []
    for sim_story in similar_stories:
        try:
            similar_test_cases.extend(chroma.get_test_cases_by_story(sim_story.get('story_key', '')))
        except Exception as e:
            print(f"[WIZ-GEN] get_test_cases_by_story failed for {sim_story.get('story_key')}: {e}")

    print(f"[WIZ-GEN] Manual generation context: {len(similar_stories)} similar stories, "
          f"{len(similar_test_cases)} similar test cases. Calling AITestGenerator.generate_test_cases()...")

    ai_generator = AITestGenerator()
    gen_result = ai_generator.generate_test_cases(
        new_story=new_story,
        similar_stories=similar_stories,
        similar_test_cases=similar_test_cases,
        num_test_cases=num_test_cases,
        clarifications=clarifications,
    )

    print(f"[WIZ-GEN] AITestGenerator returned success={gen_result.get('success')}, "
          f"num_test_cases={len(gen_result.get('test_cases', []) or [])}, error={gen_result.get('error')}")

    return _tests_from_gen_result(gen_result, new_story['story_key'])


def _render_manual_story_section():
    """Entry point for the standalone 'Generate from story text' section, for
    stories that aren't linked to any Jira epic/project. Dispatches between
    the entry form, clarifying questions (for low-context input), and the
    results/review screen based on `wiz_manual_substep`.
    """
    substep = st.session_state.get('wiz_manual_substep', 'entry')
    if substep == 'clarify':
        _render_manual_clarify_questions()
    elif substep == 'review':
        _render_manual_review()
    else:
        _render_manual_entry_form()


def _render_manual_entry_form():
    st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Generate from story ID</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="wiz-subtitle">For stories that aren\'t linked to a Jira epic/project in this wizard - '
        'enter the Jira story ID to fetch its details and generate test cases.</div>',
        unsafe_allow_html=True
    )

    gen_error = st.session_state.get('wiz_manual_gen_error')
    if gen_error:
        st.error(f"Could not generate test cases: {gen_error}")

    with st.form("wiz_manual_entry_form"):
        story_id_input = st.text_input(
            "Jira story ID *", key="wiz_manual_story_id",
            placeholder="e.g. AGRDIG-1234"
        )
        num_tests_input = st.number_input(
            "Number of test cases (optional - leave at 0 to let the AI decide)",
            min_value=0, max_value=30, value=0, step=1, key="wiz_manual_num_tests"
        )
        submitted = st.form_submit_button("Fetch & generate test cases", type="primary")

    if submitted:
        story_id = (story_id_input or "").strip().upper()
        if not story_id:
            st.error("Enter a Jira story ID.")
            return

        jira_service = st.session_state.get('jira_service')
        if jira_service is None:
            st.error("Jira connection is not available in this session.")
            return

        try:
            with st.spinner(f"Fetching {story_id} from Jira..."):
                issue = jira_service.get_issue(story_id)
        except Exception as e:
            st.error(f"Could not fetch {story_id} from Jira: {e}")
            return

        if not issue:
            st.error(f"Story {story_id} not found in Jira.")
            return

        fields = issue.get('fields', {})
        title = fields.get('summary', '')
        raw_description = jira_service._adf_to_markdown(fields.get('description', '')) or ''
        description, acceptance_criteria = _split_description_and_ac(raw_description)
        if not acceptance_criteria:
            acceptance_criteria = _extract_acceptance_criteria_field(jira_service, fields)
        ac_items = [item["text"] for item in _parse_ac_items(acceptance_criteria)]

        story = {
            'id': story_id,
            'story_key': story_id,
            'title': title,
            'description': description.strip(),
            'ac': ac_items,
            'acceptance_criteria': "\n".join(ac_items) if ac_items else acceptance_criteria.strip(),
        }
        num_test_cases = int(num_tests_input) if num_tests_input else None

        st.session_state.wiz_manual_story = story
        st.session_state.wiz_manual_num_tests_value = num_test_cases
        st.session_state.wiz_manual_gen_error = None

        if _is_low_context_story(story):
            st.session_state.wiz_manual_qa_history = []
            st.session_state.wiz_manual_answers = {}
            st.session_state.pop('wiz_manual_current_question', None)
            st.session_state.pop('wiz_manual_reasoning', None)
            st.session_state.pop('wiz_manual_category', None)
            st.session_state.wiz_manual_substep = 'clarify'
        else:
            _run_manual_generation_with_overlay(story, num_test_cases, clarifications=None)
            st.session_state.wiz_manual_substep = 'review'
        st.rerun()


def _run_manual_generation_with_overlay(story, num_test_cases, clarifications):
    with _page_loading_overlay("Generating your test cases... this usually takes less than a minute."):
        try:
            tests = _run_manual_ai_generation(story, num_test_cases=num_test_cases, clarifications=clarifications)
            st.session_state.wiz_manual_tests = tests
            st.session_state.wiz_manual_gen_error = None
        except Exception as e:
            import traceback
            print(f"[WIZ-GEN] Manual generation FAILED: {e}")
            traceback.print_exc()
            st.session_state.wiz_manual_gen_error = str(e)
            st.session_state.wiz_manual_tests = []
    st.session_state.wiz_manual_just_generated = True


def _render_manual_clarify_questions():
    """Clarifying-questions screen for the manual-story flow, mirroring
    `_render_clarify_questions` used for epic-linked stories."""
    from ai_test_generator import AITestGenerator

    story = st.session_state.get('wiz_manual_story')
    if not story:
        st.session_state.wiz_manual_substep = 'entry'
        st.rerun()
        return

    st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">A few quick questions first</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="wiz-subtitle">This story has limited description/acceptance criteria. '
        'Answering a couple of questions helps generate more accurate test cases.</div>',
        unsafe_allow_html=True
    )

    qa_history = st.session_state.setdefault('wiz_manual_qa_history', [])
    st.session_state.setdefault('wiz_manual_answers', {})

    if 'wiz_manual_current_question' not in st.session_state:
        clarifier = AITestGenerator()
        with st.spinner("Checking if anything needs clarification before generating..."):
            next_q_result = clarifier.generate_next_clarifying_question(
                story, None, qa_history, max_questions=MAX_CLARIFYING_QUESTIONS
            )
        if next_q_result.get('success') and next_q_result.get('needs_more') and next_q_result.get('question'):
            st.session_state.wiz_manual_current_question = next_q_result['question']
            st.session_state.wiz_manual_reasoning = next_q_result.get('reasoning', '')
            st.session_state.wiz_manual_category = next_q_result.get('category')
        else:
            st.session_state.wiz_manual_current_question = None

    question_item = st.session_state.get('wiz_manual_current_question')

    if not question_item:
        _run_manual_generation_with_overlay(
            story, st.session_state.get('wiz_manual_num_tests_value'),
            clarifications=st.session_state.get('wiz_manual_answers')
        )
        st.session_state.wiz_manual_substep = 'review'
        st.rerun()
        return

    q_idx = len(qa_history)
    question_text = question_item.get('question', '')
    options = [o for o in (question_item.get('options') or []) if o.strip().lower() not in ('other', 'others')]

    with st.container(border=True):
        category_label = _CLARIFY_CATEGORY_LABELS.get(st.session_state.get('wiz_manual_category'))
        if category_label:
            st.markdown(f'<span class="wiz-badge badge-grey">{category_label}</span>', unsafe_allow_html=True)
        if st.session_state.get('wiz_manual_reasoning'):
            st.caption(st.session_state.wiz_manual_reasoning)
        st.caption(f"Question {q_idx + 1} of up to {MAX_CLARIFYING_QUESTIONS}")
        st.markdown(f"**{question_text}**")

        checked_options = []
        with st.form(f"wiz_manual_clarify_form_{q_idx}"):
            if options:
                st.caption("Check all that apply, or type your own answer below")
                for opt_i, opt in enumerate(options):
                    if st.checkbox(opt, key=f"wiz_manual_opt_{q_idx}_{opt_i}"):
                        checked_options.append(opt)
            answer = st.text_input(
                "Your own answer (optional)" if options else "Your answer",
                key=f"wiz_manual_input_{q_idx}"
            )

            col1, col2, col3 = st.columns(3)
            with col1:
                next_clicked = st.form_submit_button("Next", type="primary", use_container_width=True)
            with col2:
                skip_clicked = st.form_submit_button("Skip this question", use_container_width=True)
            with col3:
                skip_all_clicked = st.form_submit_button("Skip all & generate", use_container_width=True)

        if next_clicked:
            parts = []
            if checked_options:
                parts.append(", ".join(checked_options))
            if answer and answer.strip():
                parts.append(answer.strip())
            final_answer = "; ".join(parts) if parts else ""
            if final_answer:
                st.session_state.wiz_manual_answers[question_text] = final_answer
            qa_history.append({'question': question_text, 'answer': final_answer})
            st.session_state.pop('wiz_manual_current_question', None)
            st.rerun()

        if skip_clicked:
            qa_history.append({'question': question_text, 'answer': ''})
            st.session_state.pop('wiz_manual_current_question', None)
            st.rerun()

        if skip_all_clicked:
            st.session_state.pop('wiz_manual_current_question', None)
            _run_manual_generation_with_overlay(
                story, st.session_state.get('wiz_manual_num_tests_value'),
                clarifications=st.session_state.get('wiz_manual_answers')
            )
            st.session_state.wiz_manual_substep = 'review'
            st.rerun()

    if st.button("Cancel and go back", key="wiz_manual_clarify_cancel"):
        st.session_state.wiz_manual_substep = 'entry'
        st.rerun()


def _manual_proj_feat(story):
    """Derive minimal project/feature dicts from a manual (not epic-linked)
    story's Jira key, for reuse with the shared ChromaDB-save and
    Jira/Xray-push helpers (which expect proj/feat dicts)."""
    story_id = story.get('id') or story.get('story_key') or ''
    project_key = story_id.split('-')[0] if '-' in story_id else ''
    return {'key': project_key}, {'key': None, 'name': None}


def _render_manual_review():
    story = st.session_state.get('wiz_manual_story') or {}
    if not story.get('id') and story.get('story_key'):
        # Defensive backfill: sessions started before 'id' was added to the
        # manual story dict (or any other code path that omits it) would
        # otherwise hit a KeyError when pushing to Jira, which indexes by 'id'.
        story['id'] = story['story_key']
        st.session_state.wiz_manual_story = story
    tests = st.session_state.get('wiz_manual_tests', [])

    st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Review generated test cases</div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="wiz-subtitle">Story: <b>{story.get("title", "")}</b></div>',
        unsafe_allow_html=True
    )

    gen_error = st.session_state.get('wiz_manual_gen_error')
    if gen_error:
        st.error(f"Could not generate test cases: {gen_error}")
        if st.button("Back to story entry", key="wiz_manual_review_error_back"):
            st.session_state.wiz_manual_substep = 'entry'
            st.rerun()
        return

    if st.session_state.pop('wiz_manual_just_generated', False):
        _scroll_to_top()

    st.markdown(f'<div class="wiz-stat-row">{len(tests)} test case(s) generated</div>', unsafe_allow_html=True)

    import pandas as pd
    for i, tc in enumerate(tests):
        with st.container(border=True):
            head_col, approve_col = st.columns([5, 1.2])
            with head_col:
                st.markdown(f'<div class="wiz-card-title">{tc["id"]} &middot; {tc["title"]}</div>', unsafe_allow_html=True)
            with approve_col:
                tc["approved"] = st.checkbox("Approve", value=tc.get("approved", True), key=f"manual_tc_approve_{i}")

            with st.expander("Edit details", expanded=False):
                tc["preconditions"] = st.text_area("Preconditions", tc["preconditions"], key=f"manual_tc_pre_{i}")
                steps_df = pd.DataFrame(_tc_steps_list(tc))
                for col in ["Step", "Action", "Data", "Expected Result"]:
                    if col not in steps_df.columns:
                        steps_df[col] = ""
                steps_df = steps_df[["Step", "Action", "Data", "Expected Result"]]
                edited_df = st.data_editor(
                    steps_df, key=f"manual_tc_steps_table_{i}", num_rows="dynamic",
                    use_container_width=True, hide_index=True,
                )
                edited_steps = []
                for step_idx, row in enumerate(edited_df.to_dict("records"), 1):
                    edited_steps.append({
                        "Step": row.get("Step") or step_idx,
                        "Action": row.get("Action", "") or "",
                        "Data": row.get("Data", "") or "",
                        "Expected Result": row.get("Expected Result", "") or "",
                    })
                tc["steps_raw"] = edited_steps
                tc["steps"] = "\n".join(f"{s['Step']}. {s['Action']}" for s in edited_steps)
                tc["test_data"] = "; ".join(s["Data"] for s in edited_steps if s["Data"])
                tc["expected"] = "\n".join(s["Expected Result"] for s in edited_steps if s["Expected Result"])

    approved_tests = [t for t in tests if t.get("approved", True)]
    proj, feat = _manual_proj_feat(story)

    st.markdown('<div class="wiz-section-heading">ACTIONS</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="wiz-meta">{len(approved_tests)} of {len(tests)} test cases approved</div>', unsafe_allow_html=True)

    jira_push_result = st.session_state.pop('wiz_jira_push_result', None)
    if jira_push_result is not None:
        created = jira_push_result.get('created', [])
        updated = jira_push_result.get('updated', [])
        failed = jira_push_result.get('failed', [])
        test_execution_key = jira_push_result.get('test_execution_key')
        if created:
            st.success(f"Created {len(created)} test case(s) in Jira: {', '.join(created)}")
        if updated:
            st.success(f"Updated {len(updated)} existing test case(s) in Jira: {', '.join(updated)}")
        if test_execution_key:
            st.success(f"Sub Test Execution up to date: {test_execution_key}")
        if failed:
            failed_lines = "\n".join(f"- {title or '(untitled)'}: {err}" for title, err in failed)
            st.error(f"Failed to push {len(failed)} test case(s) to Jira:\n{failed_lines}")
        if created or updated or test_execution_key:
            _scroll_to_top()

    if st.session_state.get('wiz_pending_jira_push'):
        _run_pending_jira_push(proj, feat, story)
    if st.session_state.get('wiz_show_jira_confirm'):
        _confirm_push_to_jira_dialog(proj, feat, story, approved_tests)

    back_col, regen_col, export_col, save_col, jira_col = st.columns(5)
    with back_col:
        if st.button("Start a new story", use_container_width=True, key="wiz_manual_start_over"):
            for key in ('wiz_manual_story', 'wiz_manual_tests', 'wiz_manual_gen_error', 'wiz_manual_num_tests_value',
                        'wiz_manual_qa_history', 'wiz_manual_answers', 'wiz_manual_current_question',
                        'wiz_manual_reasoning', 'wiz_manual_category'):
                st.session_state.pop(key, None)
            st.session_state.wiz_manual_substep = 'entry'
            st.rerun()
    with regen_col:
        if st.button("Regenerate", use_container_width=True, key="wiz_manual_regen"):
            _run_manual_generation_with_overlay(
                story, st.session_state.get('wiz_manual_num_tests_value'),
                clarifications=st.session_state.get('wiz_manual_answers')
            )
            st.rerun()
    with export_col:
        try:
            excel_bytes = _build_excel_bytes(approved_tests, story.get('story_key', 'MANUAL'))
            st.download_button(
                "Export to Excel",
                data=excel_bytes,
                file_name=f"test_cases_{story.get('story_key', 'manual')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                use_container_width=True,
                disabled=len(approved_tests) == 0,
                key="wiz_manual_export",
            )
        except Exception as e:
            st.button("Export to Excel", use_container_width=True, disabled=True,
                       key="wiz_manual_export_disabled", help=f"Export failed: {e}")
    with save_col:
        if st.button("Approve & save", type="primary", use_container_width=True, key="wiz_manual_review_save",
                      disabled=len(approved_tests) == 0):
            try:
                with _page_loading_overlay("Saving your test cases..."):
                    _save_approved_tests_to_chroma(proj, feat, story, approved_tests)
                    _record_generation_history(story, approved_tests)
                st.success(f"Saved {len(approved_tests)} test case(s) for {story.get('id', story.get('story_key'))} to ChromaDB.")
            except Exception as e:
                st.error(f"Failed to save test case(s): {e}")
    with jira_col:
        if st.button("Push to Jira", use_container_width=True, key="wiz_manual_review_push_jira",
                      disabled=len(approved_tests) == 0):
            st.session_state.wiz_show_jira_confirm = True
            st.rerun()


def _tc_steps_list(tc):
    """Return a list of {Step, Action, Data, Expected Result} dicts for a reviewed
    test case, preferring the structured steps captured at generation time
    (`steps_raw`) and falling back to a single synthesized step for mock/edited data."""
    steps_raw = tc.get("steps_raw")
    if steps_raw:
        return steps_raw
    return [{
        "Step": 1,
        "Action": tc.get("steps", ""),
        "Data": tc.get("test_data", ""),
        "Expected Result": tc.get("expected", ""),
    }]


def _build_excel_bytes(tests, story_id):
    """Build an in-memory Excel workbook (one row per step) for the given
    approved test cases, matching the export format used in app.py."""
    import pandas as pd
    from io import BytesIO

    rows = []
    rec_id = 1
    for tc_idx, tc in enumerate(tests, 1):
        steps = _tc_steps_list(tc)
        for step_idx, step in enumerate(steps, 1):
            rows.append({
                'RecID': rec_id,
                'Story ID': story_id,
                'Test Case ID': tc.get('id', ''),
                'Title': tc.get('title', '') if step_idx == 1 else '',
                'Step #': step.get('Step', step_idx),
                'Action': step.get('Action', ''),
                'Data': step.get('Data', ''),
                'Expected Result': step.get('Expected Result', ''),
            })
            rec_id += 1
        if tc_idx < len(tests):
            rows.append({k: '' for k in ['RecID', 'Story ID', 'Test Case ID', 'Title', 'Step #', 'Action', 'Data', 'Expected Result']})

    df = pd.DataFrame(rows)
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Test Cases', index=False)
        worksheet = writer.sheets['Test Cases']
        for idx, col in enumerate(df.columns):
            max_length = max(df[col].astype(str).apply(len).max(), len(col)) + 2
            worksheet.column_dimensions[chr(65 + idx)].width = min(max_length, 80)
    return output.getvalue()


def _save_approved_tests_to_chroma(proj, feat, story, approved_tests):
    """Persist the story and its approved test cases (with steps) into ChromaDB,
    tagged with project/feature, matching the storage pattern used in app.py."""
    from chroma_storage import ChromaTestCaseStorage

    chroma = ChromaTestCaseStorage()
    try:
        # Preserve status/priority/assignee/issue_type/labels from the story
        # already loaded in the UI (sourced from ChromaDB/Jira). store_story()
        # deletes and recreates the story's metadata from scratch, so without
        # passing these through, they'd be dropped. That would make this story
        # fail the "issue_type must be Story/Bug" and "status must be present"
        # cache-validity checks in _get_stories_for_feature() on the next load,
        # forcing a live Jira re-fetch - which silently returns an empty list
        # (and gets cached as such) if jira_service isn't yet set up in the
        # new session, making the story appear to vanish after a page refresh.
        chroma.store_story(
            story_key=story['id'],
            summary=story.get('title', ''),
            description=story.get('description', ''),
            test_case_count=len(approved_tests),
            update_existing=True,
            acceptance_criteria="\n".join(story.get('ac', [])),
            epic_key=feat.get('key'),
            project_key=proj.get('key'),
            status=story.get('status', ''),
            priority=story.get('priority', ''),
            assignee=story.get('assignee', ''),
            issue_type=story.get('issue_type', ''),
            labels=story.get('labels', ''),
        )
        for tc in approved_tests:
            chroma.store_test_case_with_steps(
                test_key=tc.get('id', ''),
                story_key=story['id'],
                summary=tc.get('title', ''),
                steps=_tc_steps_list(tc),
                update_existing=True,
                project_key=proj.get('key'),
                feature_id=feat.get('key'),
                feature_name=feat.get('name'),
                preconditions=tc.get('preconditions', ''),
                priority=tc.get('priority', ''),
                test_type=tc.get('type', ''),
            )
    except Exception as e:
        print(f"Failed to save approved test cases to ChromaDB: {e}")
        raise


def _push_approved_tests_to_jira(proj, feat, story, approved_tests, mode="add",
                                  existing_test_keys=None, create_execution=False,
                                  existing_sub_exec_key=None):
    """Create/update Jira Test issue(s) (with Xray steps) for the approved
    test cases and link them to the story.

    Args:
        mode: one of "override", "unlink", "add" - how to handle test cases
              already linked to the story (see dialog text for definitions).
        existing_test_keys: list of Jira Test issue keys currently linked to
              the story (only needed/used for "override" and "unlink").
        create_execution: if True (and existing_sub_exec_key is None), also
              create a new "Sub Test Execution" subtask containing the test(s)
              created/updated by this push. Ignored if existing_sub_exec_key
              is given - an existing one is reused/updated instead.
        existing_sub_exec_key: key of a "Sub Test Execution" subtask already
              linked to the story (from a previous push). When given, that
              subtask is kept up to date instead of asking the user/creating
              a new one: overridden tests stay in it, newly created tests are
              added to it, and tests removed from the story ("unlink") are
              also removed from it.

    Returns {'created': [...], 'updated': [...], 'failed': [...],
             'test_execution_key': str or None}.
    """
    xray_client = _get_xray_client()
    if xray_client is None:
        return {'created': [], 'updated': [], 'failed': [(tc.get('title', ''), 'Xray client not available. Check Xray credentials.') for tc in approved_tests], 'test_execution_key': None}

    existing_test_keys = existing_test_keys or []
    created = []
    updated = []
    failed = []

    from jira_service import JiraService

    if mode == "unlink":
        jira_service = JiraService()
        for test_key in existing_test_keys:
            jira_service.unlink_issue(test_key, story['id'], link_type="Test")
        if existing_sub_exec_key:
            xray_client.remove_tests_from_execution(existing_sub_exec_key, existing_test_keys)

    if mode == "override" and existing_test_keys:
        jira_service = JiraService()
        for idx, tc in enumerate(approved_tests):
            try:
                if idx < len(existing_test_keys):
                    test_key = existing_test_keys[idx]
                    issue = jira_service.get_issue(test_key, fields=['summary'])
                    result = xray_client.update_test_in_jira(
                        test_key=test_key,
                        test_issue_id=issue.get('id'),
                        summary=tc.get('title', ''),
                        steps=_tc_steps_list(tc),
                    )
                    tc['jira_test_key'] = result.get('key')
                    updated.append(result.get('key'))
                else:
                    result = xray_client.create_test_in_jira(
                        project_key=proj.get('key'),
                        summary=tc.get('title', ''),
                        steps=_tc_steps_list(tc),
                        story_key=story['id'],
                        description=tc.get('preconditions', '') or '',
                    )
                    tc['jira_test_key'] = result.get('key')
                    created.append(result.get('key'))
            except Exception as e:
                print(f"[WIZ-JIRA] Failed to push test case '{tc.get('title', '')}' to Jira: {e}")
                failed.append((tc.get('title', ''), str(e)))
        # Overridden (updated) tests keep the same key, so they're already
        # members of the existing Sub Test Execution if they were before.
        # Only the newly created extra ones (if more new tests than old) need
        # to be added to it.
        test_execution_key = _sync_test_execution(
            xray_client, proj, story, new_test_keys=created,
            create_execution=create_execution, existing_sub_exec_key=existing_sub_exec_key,
        )
        return {'created': created, 'updated': updated, 'failed': failed, 'test_execution_key': test_execution_key}

    for tc in approved_tests:
        try:
            result = xray_client.create_test_in_jira(
                project_key=proj.get('key'),
                summary=tc.get('title', ''),
                steps=_tc_steps_list(tc),
                story_key=story['id'],
                description=tc.get('preconditions', '') or '',
            )
            tc['jira_test_key'] = result.get('key')
            created.append(result.get('key'))
        except Exception as e:
            print(f"[WIZ-JIRA] Failed to push test case '{tc.get('title', '')}' to Jira: {e}")
            failed.append((tc.get('title', ''), str(e)))

    test_execution_key = _sync_test_execution(
        xray_client, proj, story, new_test_keys=created,
        create_execution=create_execution, existing_sub_exec_key=existing_sub_exec_key,
    )
    return {'created': created, 'updated': updated, 'failed': failed, 'test_execution_key': test_execution_key}


def _sync_test_execution(xray_client, proj, story, new_test_keys, create_execution, existing_sub_exec_key=None):
    """Keep the story's "Sub Test Execution" subtask in sync with newly
    created test keys from this push.

    - If existing_sub_exec_key is given, the newly created tests are added to
      it (updated/kept tests already belong to it since they reuse the same
      key) and that same key is returned.
    - Otherwise, if create_execution is True and there is at least one new
      test key, a brand-new "Sub Test Execution" subtask (named
      "QA - <story title>") is created containing them.

    Returns the sub test execution key, or None if neither applies/it fails.
    """
    if existing_sub_exec_key:
        if new_test_keys:
            xray_client.add_tests_to_execution(existing_sub_exec_key, new_test_keys)
        return existing_sub_exec_key

    if not create_execution or not new_test_keys:
        return None
    try:
        result = xray_client.create_sub_test_execution_in_jira(
            project_key=proj.get('key'),
            story_key=story['id'],
            test_keys=new_test_keys,
            summary=f"QA - {story.get('title', story['id'])}",
        )
        return result.get('key')
    except Exception as e:
        print(f"[WIZ-JIRA] Failed to create Sub Test Execution for story '{story['id']}': {e}")
        return None


def _render_jira_push_result_banner(jira_push_result):
    """Renders the Push to Jira success result using the same top success-banner
    position/style as the "Saved ... to ChromaDB" message (Approve & Save)."""
    created = jira_push_result.get('created', [])
    updated = jira_push_result.get('updated', [])
    failed = jira_push_result.get('failed', [])
    test_execution_key = jira_push_result.get('test_execution_key')

    lines = []
    if created:
        lines.append(f"Created {len(created)} test case(s) in Jira: {', '.join(created)}")
    if updated:
        lines.append(f"Updated {len(updated)} existing test case(s) in Jira: {', '.join(updated)}")
    if test_execution_key:
        lines.append(f"Sub Test Execution up to date: {test_execution_key}")
    if lines:
        banner_html = "<br>".join(lines)
        st.markdown(
            f'<div class="wiz-success-banner"><strong>{banner_html}</strong></div>',
            unsafe_allow_html=True
        )
    if failed:
        failed_lines = "\n".join(f"- {title or '(untitled)'}: {err}" for title, err in failed)
        st.error(f"Failed to push {len(failed)} test case(s) to Jira:\n{failed_lines}")


def _run_pending_jira_push(proj, feat, story):
    """Runs the deferred Jira/Xray push (stashed by the confirmation dialog)
    behind the same full-page loading overlay used by "Saving your test
    cases...", after the confirmation popup has already been closed on a
    clean rerun."""
    pending = st.session_state.pop('wiz_pending_jira_push', None)
    if not pending:
        return
    approved_tests = pending["approved_tests"]
    with _page_loading_overlay(f"Creating {len(approved_tests)} test case(s) in Jira..."):
        result = _push_approved_tests_to_jira(
            proj, feat, story, approved_tests,
            mode=pending["mode"], existing_test_keys=pending["existing_test_keys"],
            create_execution=pending["create_execution"],
            existing_sub_exec_key=pending["existing_sub_exec_key"],
        )
    st.session_state.wiz_jira_push_result = result
    st.rerun()


@st.dialog("Push test cases to Jira")
def _confirm_push_to_jira_dialog(proj, feat, story, approved_tests):
    # The Xray/Jira lookups below are only needed to decide which confirmation
    # copy to show (and are the reason this popup used to feel slow to open).
    # They're cached per-story in session_state so the popup opens instantly
    # on the first render (showing a brief inline spinner) and doesn't redo
    # the network calls on every later rerun of this dialog (e.g. toggling
    # the "create sub test execution" radio button).
    cache_key = 'wiz_jira_confirm_lookup'
    cached = st.session_state.get(cache_key)
    if cached is not None and cached.get('story_id') == story['id']:
        existing_test_keys = cached['existing_test_keys']
        existing_sub_exec_key = cached['existing_sub_exec_key']
    else:
        with st.spinner("Checking Jira/Xray for existing test cases..."):
            xray_client = _get_xray_client()
            existing_test_keys = []
            existing_sub_exec_key = None
            if xray_client is not None:
                try:
                    existing_test_keys = xray_client.get_tests_for_story(story['id'])
                except Exception:
                    existing_test_keys = []
                try:
                    from jira_service import JiraService
                    existing_sub_exec_key = JiraService().get_sub_test_execution_key(story['id'])
                except Exception:
                    existing_sub_exec_key = None
        st.session_state[cache_key] = {
            'story_id': story['id'],
            'existing_test_keys': existing_test_keys,
            'existing_sub_exec_key': existing_sub_exec_key,
        }

    # Only ask about creating a sub test execution task when the story does
    # not already have one. If it already has one, it's always kept in sync
    # (no extra question needed).
    create_execution = False
    if not existing_sub_exec_key:
        exec_choice = st.radio(
            "Test execution",
            options=["no", "yes"],
            format_func=lambda v: {
                "no": "Create test cases in Jira without creating a sub test execution task",
                "yes": "Create test cases in Jira and also create a sub test execution task",
            }[v],
            key="wiz_jira_push_exec_choice",
        )
        create_execution = exec_choice == "yes"
    else:
        st.info(f"Existing Sub Test Execution **{existing_sub_exec_key}** will be kept up to date.")

    if not existing_test_keys:
        st.write(
            f"This will create **{len(approved_tests)}** new Test issue(s) in Jira project "
            f"**{proj.get('key')}** and link them to story **{story['id']}**."
        )
        if existing_sub_exec_key:
            st.write(f"The new test(s) will also be added to **{existing_sub_exec_key}**.")
        elif create_execution:
            st.write(
                f"A **Sub Test Execution** subtask named **\"QA - {story['title']}\"** will "
                "also be created under this story, with these test(s) added to it."
            )
        st.caption("This creates real issues in Jira and cannot be undone automatically.")
        cancel_col, confirm_col = st.columns(2)
        with cancel_col:
            if st.button("Cancel", use_container_width=True, key="wiz_jira_push_cancel"):
                st.session_state.wiz_show_jira_confirm = False
                st.session_state.pop(cache_key, None)
                st.rerun()
        with confirm_col:
            if st.button("Yes, push to Jira", type="primary", use_container_width=True, key="wiz_jira_push_confirm"):
                # Close the confirmation popup immediately and defer the actual
                # Jira/Xray push to a clean rerun, so the full-page loading
                # overlay shows cleanly instead of behind the lingering dialog
                # (same pattern used for "Check & generate").
                st.session_state.wiz_show_jira_confirm = False
                st.session_state.pop(cache_key, None)
                st.session_state.wiz_pending_jira_push = {
                    "approved_tests": approved_tests, "mode": "add",
                    "existing_test_keys": None, "create_execution": create_execution,
                    "existing_sub_exec_key": existing_sub_exec_key,
                }
                st.rerun()
        return

    st.write(
        f"Story **{story['id']}** already has **{len(existing_test_keys)}** test case(s) in Jira: "
        f"{', '.join(existing_test_keys)}."
    )
    st.write(f"You are about to push **{len(approved_tests)}** newly generated test case(s). What should happen to the existing ones?")

    choice = st.radio(
        "Choose an option",
        options=["override", "unlink", "add"],
        format_func=lambda v: {
            "override": "Replace existing test cases - update their titles and steps with the new ones (extra new ones are added if you have more)",
            "unlink": "Remove existing test cases from this story and add the new ones instead",
            "add": "Keep existing test cases and add the new ones alongside them",
        }[v],
        key="wiz_jira_push_mode",
    )
    if existing_sub_exec_key:
        st.caption(
            f"The Sub Test Execution **{existing_sub_exec_key}** will be updated to match: "
            "replaced/overridden tests stay in it, newly added tests are added to it, and "
            "unlinked tests are removed from it."
        )
    st.caption("This updates real data in Jira and cannot be undone automatically.")

    cancel_col, confirm_col = st.columns(2)
    with cancel_col:
        if st.button("Cancel", use_container_width=True, key="wiz_jira_push_cancel_existing"):
            st.session_state.wiz_show_jira_confirm = False
            st.session_state.pop(cache_key, None)
            st.rerun()
    with confirm_col:
        if st.button("Confirm", type="primary", use_container_width=True, key="wiz_jira_push_confirm_existing"):
            # Close the confirmation popup immediately and defer the actual
            # Jira/Xray push to a clean rerun (same pattern as above).
            st.session_state.wiz_show_jira_confirm = False
            st.session_state.pop(cache_key, None)
            st.session_state.wiz_pending_jira_push = {
                "approved_tests": approved_tests, "mode": choice,
                "existing_test_keys": existing_test_keys, "create_execution": create_execution,
                "existing_sub_exec_key": existing_sub_exec_key,
            }
            st.rerun()


def _record_generation_history(story, approved_tests):
    """Append a record of this save to the in-session generation history list,
    shown on the "Generation history" screen. Version number increments per
    story each time it is saved again in this session."""
    from datetime import datetime
    from config import Config

    history = st.session_state.get('wiz_generation_history', [])
    prior_versions = [h['version'] for h in history if h['story_id'] == story['id']]
    version = max(prior_versions, default=0) + 1

    author_email = Config.JIRA_EMAIL or "Unknown user"
    author = author_email.split("@")[0].replace(".", " ").title() if "@" in author_email else author_email

    history.append({
        "story_id": story['id'],
        "title": story.get('title', ''),
        "author": author,
        "date": datetime.now().strftime("%b %d, %Y"),
        "version": version,
        "test_case_count": len(approved_tests),
    })
    st.session_state.wiz_generation_history = history


def _render_review_test_cases():
    proj, feat, story = _current_story()

    gen_error = st.session_state.get('wiz_gen_error')
    if gen_error:
        st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
        st.markdown('<div class="wiz-title">Generation failed</div>', unsafe_allow_html=True)
        st.error(f"Could not generate test cases: {gen_error}")
        if st.button("Back to story", key="wiz_gen_error_back"):
            st.session_state.wiz_gen_error = None
            st.session_state.wiz_step = 2
            st.rerun()
        return

    if 'wiz_tests' not in st.session_state or st.session_state.get('wiz_tests_story') != story['id']:
        st.session_state.wiz_tests = [dict(t) for t in MOCK_GENERATED_TESTS]
        st.session_state.wiz_tests_story = story['id']

    st.markdown('<div class="wiz-kicker">Test case generator</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-title">Review and approve test cases</div>', unsafe_allow_html=True)
    st.markdown('<div class="wiz-subtitle">Edit, approve, regenerate, export, or save the generated test cases.</div>', unsafe_allow_html=True)
    _render_stepper(3)
    _selector_pill_row()

    jira_push_result = st.session_state.pop('wiz_jira_push_result', None)
    save_msg = st.session_state.get('wiz_save_success_msg')
    if jira_push_result is not None:
        # A just-completed Push to Jira is always the most recent action, so
        # it takes priority over a stale "Saved ... to ChromaDB" message left
        # over from an earlier Approve & Save on this same story.
        st.session_state.pop('wiz_save_success_msg', None)
        st.session_state.pop('wiz_save_success_story', None)
        _render_jira_push_result_banner(jira_push_result)
        _scroll_to_top()
    elif save_msg and st.session_state.get('wiz_save_success_story') == story['id']:
        st.markdown(
            f'<div class="wiz-success-banner"><strong>{save_msg}</strong></div>',
            unsafe_allow_html=True
        )
        _scroll_to_top()
    else:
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

    st.markdown('<div class="wiz-section-heading">REVIEW & APPROVE</div>', unsafe_allow_html=True)
    import pandas as pd
    for i, tc in enumerate(st.session_state.wiz_tests):
        with st.container(border=True):
            head_col, approve_col = st.columns([5, 1.2])
            with head_col:
                st.markdown(f'<div class="wiz-card-title">{tc["id"]} &middot; {tc["title"]}</div>', unsafe_allow_html=True)
            with approve_col:
                tc["approved"] = st.checkbox("Approve", value=tc.get("approved", True), key=f"tc_approve_{i}")

            with st.expander("Edit details", expanded=False):
                tc["preconditions"] = st.text_area("Preconditions", tc["preconditions"], key=f"tc_pre_{i}")

                st.markdown("**Steps**")
                steps_df = pd.DataFrame(_tc_steps_list(tc))
                for col in ["Step", "Action", "Data", "Expected Result"]:
                    if col not in steps_df.columns:
                        steps_df[col] = ""
                steps_df = steps_df[["Step", "Action", "Data", "Expected Result"]]
                edited_df = st.data_editor(
                    steps_df,
                    key=f"tc_steps_table_{i}",
                    num_rows="dynamic",
                    use_container_width=True,
                    hide_index=True,
                )
                edited_steps = []
                for step_idx, row in enumerate(edited_df.to_dict("records"), 1):
                    edited_steps.append({
                        "Step": row.get("Step") or step_idx,
                        "Action": row.get("Action", "") or "",
                        "Data": row.get("Data", "") or "",
                        "Expected Result": row.get("Expected Result", "") or "",
                    })
                tc["steps_raw"] = edited_steps
                tc["steps"] = "\n".join(f"{s['Step']}. {s['Action']}" for s in edited_steps)
                tc["test_data"] = "; ".join(s["Data"] for s in edited_steps if s["Data"])
                tc["expected"] = "\n".join(s["Expected Result"] for s in edited_steps if s["Expected Result"])

    approved_tests = [t for t in st.session_state.wiz_tests if t.get("approved", True)]

    st.markdown('<div class="wiz-section-heading">ACTIONS</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="wiz-meta">{len(approved_tests)} of {len(st.session_state.wiz_tests)} test cases approved</div>', unsafe_allow_html=True)

    if st.session_state.get('wiz_pending_jira_push'):
        _run_pending_jira_push(proj, feat, story)
    if st.session_state.get('wiz_show_jira_confirm'):
        _confirm_push_to_jira_dialog(proj, feat, story, approved_tests)

    with st.bottom:
        st.markdown('<div class="wiz-bottom-bar">', unsafe_allow_html=True)
        back_col, regen_col, export_col, save_col, jira_col = st.columns([1, 1, 1, 1, 1])
        with back_col:
            if st.button("Back to story", use_container_width=True, key="wiz_review_back"):
                st.session_state.wiz_step = 2
                st.rerun()
        with regen_col:
            if st.button("Regenerate", use_container_width=True, key="wiz_review_regen"):
                st.session_state.pop('wiz_save_success_msg', None)
                st.session_state.pop('wiz_save_success_story', None)
                _run_generation_with_overlay(proj, feat, story)
                st.rerun()
        with export_col:
            try:
                excel_bytes = _build_excel_bytes(approved_tests, story['id'])
                from datetime import datetime
                st.download_button(
                    "Export to Excel",
                    data=excel_bytes,
                    file_name=f"test_cases_{story['id']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    key="wiz_review_export",
                    disabled=len(approved_tests) == 0,
                )
            except Exception as e:
                st.button("Export to Excel", use_container_width=True, disabled=True, key="wiz_review_export_disabled",
                           help=f"Export failed: {e}")
        with save_col:
            if st.button("Approve & save", type="primary", use_container_width=True, key="wiz_review_save",
                          disabled=len(approved_tests) == 0):
                try:
                    with _page_loading_overlay("Saving your test cases..."):
                        _save_approved_tests_to_chroma(proj, feat, story, approved_tests)
                        _record_generation_history(story, approved_tests)
                    st.session_state.wiz_save_success_msg = f"Saved {len(approved_tests)} test case(s) for {story['id']} to ChromaDB."
                    st.session_state.wiz_save_success_story = story['id']
                    st.rerun()
                except Exception as e:
                    st.error(f"Failed to save test case(s): {e}")
        with jira_col:
            if st.button("Push to Jira", use_container_width=True, key="wiz_review_push_jira",
                          disabled=len(approved_tests) == 0):
                st.session_state.wiz_show_jira_confirm = True
                st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)


def _get_existing_tests_for_library(story_id):
    """Fetch the real, already-stored test cases for a story from ChromaDB,
    shaped for the library table (id, title, preconditions, steps, test_data,
    expected)."""
    from chroma_storage import ChromaTestCaseStorage

    chroma = ChromaTestCaseStorage()
    try:
        raw_tests = chroma.get_test_cases_by_story(story_id)
    except Exception as e:
        print(f"[WIZ] Failed to load existing test cases for {story_id}: {e}")
        raw_tests = []

    tests = []
    for tc in raw_tests:
        steps = tc.get('steps') or []
        steps_lines = [f"{s.get('Step', i + 1)}. {s.get('Action', '')}" for i, s in enumerate(steps)]
        data_lines = [s.get('Data', '') for s in steps if s.get('Data')]
        expected_lines = [s.get('Expected Result', '') for s in steps if s.get('Expected Result')]
        tests.append({
            "id": tc.get('test_case_key') or tc.get('test_key') or tc.get('id', ''),
            "title": tc.get('title') or tc.get('summary', ''),
            "preconditions": "",
            "steps": "\n".join(steps_lines),
            "steps_raw": steps,
            "test_data": "; ".join(data_lines),
            "expected": "\n".join(expected_lines),
        })
    return tests


def _render_test_case_library():
    proj, feat, story = _current_story()
    if (st.session_state.get('wiz_library_tests_cache_story') == story['id']
            and st.session_state.get('wiz_library_tests_cache') is not None):
        tests = st.session_state.wiz_library_tests_cache
    else:
        tests = _get_existing_tests_for_library(story['id'])

    history = st.session_state.get('wiz_generation_history', [])
    story_history = [h for h in history if h['story_id'] == story['id']]
    latest = max(story_history, key=lambda h: h['version']) if story_history else None
    version_label = f"Version {latest['version']}" if latest else "Imported from Xray"
    approved_caption = (
        f"{version_label} &middot; Approved by {latest['author']} &middot; {latest['date']}"
        if latest else f"{version_label} &middot; Existing test cases linked in Jira/Xray"
    )

    if st.button("Back to test case generator", key="lib_back_to_wizard"):
        st.session_state.pop('wiz_library_tests_cache', None)
        st.session_state.pop('wiz_library_tests_cache_story', None)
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
            try:
                excel_bytes = _build_excel_bytes(tests, story['id'])
                from datetime import datetime
                st.download_button(
                    "Export to Excel",
                    data=excel_bytes,
                    file_name=f"test_cases_{story['id']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    key="lib_export",
                    disabled=len(tests) == 0,
                )
            except Exception as e:
                st.button("Export to Excel", use_container_width=True, disabled=True, key="lib_export_disabled",
                           help=f"Export failed: {e}")
        with regen_col:
            if st.button("Override & Regenerate", type="primary", use_container_width=True, key="lib_regen"):
                st.session_state.wiz_view = 'wizard'
                _run_generation_with_overlay(proj, feat, story)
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
                f'<span class="wiz-meta">{version_label}</span></div>',
                unsafe_allow_html=True
            )

    st.markdown(
        '<div class="wiz-success-banner">These test cases are already in your database.<br>'
        'You can export this version or regenerate a new draft. Existing cases are replaced '
        'only when a new version is approved and saved.</div>',
        unsafe_allow_html=True
    )

    head_col, search_col = st.columns([3, 3])
    with head_col:
        st.markdown(f"**Existing test cases** &nbsp; `{len(tests)}`")
        st.caption(approved_caption)
    with search_col:
        st.text_input("Search test cases", placeholder="Search test cases...",
                       label_visibility="collapsed", key="lib_search")

    query = st.session_state.get("lib_search", "") or ""

    filtered = tests
    if query:
        filtered = [t for t in filtered if query.lower() in t['title'].lower() or query.lower() in t['id'].lower()]

    if not tests:
        st.caption("No test cases found in the database for this story yet.")
        return

    header_cols = st.columns([2.6, 2.2, 2.2, 1.8, 2.4])
    headers = ["Test Case Title", "Preconditions", "Steps", "Test Data", "Expected Results"]
    for col, h in zip(header_cols, headers):
        col.markdown(f'<span class="wiz-meta"><b>{h}</b></span>', unsafe_allow_html=True)

    for tc in filtered:
        row_cols = st.columns([2.6, 2.2, 2.2, 1.8, 2.4])
        row_cols[0].markdown(
            f'<div class="wiz-meta">{tc["id"]}</div><div class="wiz-card-title">{tc["title"]}</div>',
            unsafe_allow_html=True
        )
        row_cols[1].markdown(f'<div class="wiz-meta">{tc["preconditions"]}</div>', unsafe_allow_html=True)
        row_cols[2].markdown(f'<div class="wiz-meta">{tc["steps"].replace(chr(10), "<br>")}</div>', unsafe_allow_html=True)
        row_cols[3].markdown(f'<div class="wiz-meta">{tc["test_data"]}</div>', unsafe_allow_html=True)
        row_cols[4].markdown(f'<div class="wiz-meta">{tc["expected"]}</div>', unsafe_allow_html=True)
        st.markdown('<div class="wiz-divider" style="margin:6px 0;"></div>', unsafe_allow_html=True)
