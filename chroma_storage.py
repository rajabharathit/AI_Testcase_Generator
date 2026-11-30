"""
ChromaDB Storage for Test Cases
2-Collection Architecture: Stories and Test Cases
Test steps are stored as JSON array in test case metadata (all steps in one row)
"""
import chromadb
from chromadb.config import Settings
from typing import List, Dict, Optional
import json
from datetime import datetime
import html
import re

# Cache PersistentClient instances per persist_directory so that creating
# multiple ChromaTestCaseStorage() instances in the same process (which
# happens throughout the UI) reuses the same underlying chromadb client
# instead of constructing a new one each time. Chromadb raises an error if
# you try to create a second client for the same path with different
# settings in-process, which previously caused the code to silently fall
# back to a deprecated/broken client configuration and made epic/story
# fetches fail with "0 epics"/"0 stories".
_CLIENT_CACHE: Dict[str, "chromadb.ClientAPI"] = {}


def _get_persistent_client(persist_directory: str):
    client = _CLIENT_CACHE.get(persist_directory)
    if client is None:
        client = chromadb.PersistentClient(path=persist_directory)
        _CLIENT_CACHE[persist_directory] = client
    return client


class ChromaTestCaseStorage:
    """Storage manager for test cases in ChromaDB with 2-collection architecture.
    Test steps are stored as JSON array in test case metadata (all steps in one row)."""

    @staticmethod
    def _format_created_at(created_at: str) -> str:
        """Formats an ISO datetime string (e.g. 2026-11-27T16:10:00+05:30) into
        a single display string "27-Nov-2026 | 04:10 PM" for the ChromaDB Viewer.
        Returns "N/A" if created_at is missing/unparseable (never invents a date
        for old records that predate this field)."""
        if not created_at:
            return "N/A"
        try:
            dt = datetime.fromisoformat(created_at)
            return dt.strftime("%d-%b-%Y | %I:%M %p")
        except Exception:
            return "N/A"

    @staticmethod
    def _normalize_test_id(test_id: str) -> str:
        """Normalizes legacy test case IDs that contain the old "_AI_TC" infix
        (e.g. "EAG-4839_AI_TC007") to the current "_TC" format
        (e.g. "EAG-4839_TC007"), for display purposes. Records already stored
        in the old format are never renamed in ChromaDB itself - only the
        displayed value is normalized."""
        if not test_id:
            return test_id
        return re.sub(r'_AI_TC', '_TC', test_id)

    @staticmethod
    def _clean_text(text: str) -> str:
        """Clean text from encoding issues and HTML entities"""
        if not text:
            return ""

        # First decode HTML entities
        text = html.unescape(text)

        # Fix common Windows-1252 to UTF-8 encoding issues from JIRA/Excel
        # These are multi-character patterns that appear when text is incorrectly decoded
        replacements = {
            # Bullet points - MOST COMMON ISSUE
            'â€¢': '•', # This is THE EXACT pattern you're seeing!
            '\u2022': '•',
            'â— ': '•',
            'â—\u008f': '•',

            # Dashes
            'â€"': '—', # Em dash
            'â€"': '–', # En dash
            'â€"': '−', # Minus
            '\u2013': '–', # En dash
            '\u2014': '—', # Em dash
            '\u2212': '−', # Minus

            # Quotes
            'â€˜': ''', # Left single quote
            'â€™': ''', # Right single quote
            'â€œ': '"', # Left double quote
            'â€': '"', # Right double quote
            '\u2018': ''', # Left single quote
            '\u2019': ''', # Right single quote
            '\u201c': '"', # Left double quote
            '\u201d': '"', # Right double quote

            # Ellipsis
            'â€¦': '…',
            '\u2026': '…',

            # Spaces
            '\u00a0': ' ', # Non-breaking space
            '\xa0': ' ', # Non-breaking space (another form)
            '\u202f': ' ', # Narrow no-break space

            # Apostrophe variations
            'â€™': "'",
            '\u2019': "'",

            # Fractions and symbols
            'Â½': '½',
            'Â¼': '¼',
            'Â¾': '¾',
            'Â°': '°',
            'Â©': '©',
            'Â®': '®',

            # Remove standalone Â (appears before special chars in UTF-8 issues)
            'Â': '',

            # Other common issues
            '\u200b': '', # Zero-width space
            '\ufeff': '', # BOM character
            '\u00ad': '', # Soft hyphen
        }

        # Apply replacements - ORDER MATTERS! Do longer patterns first
        for old, new in sorted(replacements.items(), key=lambda x: -len(x[0])):
            text = text.replace(old, new)

        # Try to fix any remaining mojibake (double-encoded UTF-8)
        try:
            # If text looks like it's been double-encoded, try to fix it
            if any(char in text for char in ['Ã', 'â', 'Ã©', 'Ã¨', 'Ã ', 'Ã¢']):
                try:
                    # Encode as Latin-1 then decode as UTF-8
                    text = text.encode('latin-1').decode('utf-8')
                except (UnicodeDecodeError, UnicodeEncodeError):
                    pass # If it fails, keep the original
        except:
            pass

        # Remove any remaining invalid UTF-8 sequences
        text = text.encode('utf-8', errors='ignore').decode('utf-8', errors='ignore')

        # Clean up multiple spaces but preserve newlines
        text = re.sub(r'[ \t]+', ' ', text) # Only clean spaces/tabs, not all whitespace

        return text.strip()

    def __init__(self, persist_directory: str = "./chroma_db"):
        """Initialize ChromaDB client with 4 collections (epics, stories, test_cases, imports).
        Test steps are stored as JSON in test_cases metadata."""
        self.client = _get_persistent_client(persist_directory)

        # Create or get collections
        self.epics = self.client.get_or_create_collection(
            name="epics",
            metadata={"description": "JIRA Epics"}
        )

        self.stories = self.client.get_or_create_collection(
            name="stories",
            metadata={"description": "JIRA Stories"}
        )

        self.test_cases = self.client.get_or_create_collection(
            name="test_cases_v2",
            metadata={"description": "Test Cases with steps as JSON in metadata"}
        )

        self.bulk_imports = self.client.get_or_create_collection(
            name="bulk_imports",
            metadata={"description": "Bulk import tracking records"}
        )

        self.features = self.client.get_or_create_collection(
            name="features",
            metadata={"description": "Project Features grouping stories and test cases"}
        )

    # ========== STORAGE METHODS (2-COLLECTION WITH STEPS AS JSON) ==========

    def store_complete_story_with_tests(self, story_key: str, story_summary: str,
                                        story_description: str, test_cases_list: List[Dict],
                                        update_existing: bool = False,
                                        progress_callback=None, status_callback=None) -> Dict:
        """
        Store complete story with test cases (steps stored as JSON in test case metadata)

        Args:
            story_key: JIRA story key (e.g., 'AGRDIG-3306')
            story_summary: Story summary/title
            story_description: Story description
            test_cases_list: List of test case dictionaries with steps
            update_existing: If True, update existing data
            progress_callback: Optional callback function(progress_percent: float)
            status_callback: Optional callback function(status_text: str)

        Returns:
            Dictionary with storage statistics
        """
        import time

        print(f"{'='*80}")
        print(f" Storing Story with Test Cases (Steps as JSON in metadata)")

        stats = {
            'story_added': 0,
            'test_cases_added': 0,
            'total_steps': 0,
            'story_updated': 0,
            'test_cases_updated': 0
        }

        # 1. Store Story
        if status_callback:
            status_callback(" Storing Story...")
        if progress_callback:
            progress_callback(0.1)

        print(" Storing Story... ", end='', flush=True)
        story_start = time.time()
        story_result = self.store_story(story_key, story_summary, story_description,
                                        len(test_cases_list), update_existing)
        story_time = time.time() - story_start
        print(f" ({story_time:.2f}s)")

        if story_result['action'] == 'added':
            stats['story_added'] = 1
        elif story_result['action'] == 'updated':
            stats['story_updated'] = 1

        if progress_callback:
            progress_callback(0.3)

        # 2. Store Test Cases with steps as JSON
        if status_callback:
            status_callback(f" Storing {len(test_cases_list)} Test Cases with steps...")

        print(" Storing Test Cases with Steps... ", end='', flush=True)
        tc_start = time.time()

        for idx, test_case in enumerate(test_cases_list):
            test_key = test_case.get('key', test_case.get('id', ''))
            title = test_case.get('title', '')
            steps = test_case.get('steps', [])

            # Store test case with steps as JSON in metadata
            tc_result = self.store_test_case_with_steps(
                test_key, story_key, title, steps, update_existing
            )

            if tc_result['action'] == 'added':
                stats['test_cases_added'] += 1
            elif tc_result['action'] == 'updated':
                stats['test_cases_updated'] += 1

            stats['total_steps'] += len(steps)

            # Update progress
            if progress_callback and len(test_cases_list) > 0:
                progress = 0.3 + (0.7 * (idx + 1) / len(test_cases_list))
                progress_callback(progress)

        tc_time = time.time() - tc_start
        print(f" ({tc_time:.2f}s)")

        total_time = story_time + tc_time

        print(f"\n{'='*80}")
        print(f" Storage Complete! (Total: {total_time:.2f}s)")
        print(f" Stories: {stats['story_added']} added, {stats['story_updated']} updated")
        print(f" Test Cases: {stats['test_cases_added']} added, {stats['test_cases_updated']} updated")
        print(f" Total Steps (stored as JSON): {stats['total_steps']}")
        print(f"{'='*80}\n")

        return stats

    def store_story(self, story_key: str, summary: str, description: str,
                   test_case_count: int = 0, update_existing: bool = False,
                   epic_key: str = None, **kwargs) -> Dict:
        """Store a single story in stories collection"""
        # Check if story exists
        existing_created_at = None
        try:
            existing = self.stories.get(ids=[story_key], include=['metadatas'])
            exists = len(existing['ids']) > 0
            if exists and existing.get('metadatas'):
                # Preserve the original created_at (falling back to the legacy
                # stored_at field for records created before this field existed)
                # so re-saving/updating a story never resets its creation time.
                old_meta = existing['metadatas'][0] or {}
                existing_created_at = old_meta.get('created_at') or old_meta.get('stored_at')
        except:
            exists = False

        if exists and not update_existing:
            return {'action': 'skipped', 'story_key': story_key}

        if exists and update_existing:
            # Delete old version
            self.stories.delete(ids=[story_key])

        # Parse description to extract Description and Acceptance Criteria
        story_description = ""
        acceptance_criteria = ""

        # Check if acceptance_criteria is provided as a kwarg (from story import)
        if 'acceptance_criteria' in kwargs:
            acceptance_criteria = kwargs.pop('acceptance_criteria') # Remove from kwargs
            story_description = description
        elif "Description:" in description and "Acceptance Criteria:" in description:
            # Parse from combined description (from epic import)
            parts = description.split("Acceptance Criteria:")
            desc_part = parts[0].replace("Description:", "").strip()
            ac_part = parts[1].strip() if len(parts) > 1 else ""
            story_description = desc_part
            acceptance_criteria = ac_part
        else:
            story_description = description

        # Clean all text fields from encoding issues
        summary = self._clean_text(summary)
        story_description = self._clean_text(story_description)
        acceptance_criteria = self._clean_text(acceptance_criteria)

        # Prepare document (for embedding) - include all text
        document = f"{summary}\n\n{story_description}\n\n{acceptance_criteria}"

        # Metadata - store title, description, and acceptance criteria separately (full text, no truncation)
        metadata = {
            "story_key": story_key,
            "title": summary, # This is the story title
            "description": story_description if story_description else "",
            "acceptance_criteria": acceptance_criteria if acceptance_criteria else "",
            "test_case_count": str(test_case_count),
            "stored_at": datetime.now().isoformat(),
            # created_at is set once, the first time this story is stored, and
            # preserved on every subsequent update - never overwritten on re-save.
            "created_at": existing_created_at or datetime.now().isoformat(),
        }

        # Add epic_key if provided
        if epic_key:
            metadata["epic_key"] = epic_key

        # Add any additional kwargs to metadata
        for key, value in kwargs.items():
            if key not in metadata:
                metadata[key] = str(value)

        # Add to collection
        self.stories.add(
            ids=[story_key],
            documents=[document],
            metadatas=[metadata]
        )

        action = 'updated' if exists else 'added'
        return {'action': action, 'story_key': story_key}

    def store_test_case_with_steps(self, test_key: str, story_key: str, summary: str,
                                   steps: List[Dict], update_existing: bool = False,
                                   title: str = None, project_key: str = None,
                                   feature_id: str = None, feature_name: str = None,
                                   source: str = "ai_generated",
                                   preconditions: str = None,
                                   priority: str = None,
                                   test_type: str = None) -> Dict:
        """
        Store a single test case with ALL steps as a formatted string in metadata (single row)

        Args:
            test_key: Test case key
            story_key: Parent story key
            summary: Test case summary
            steps: List of step dictionaries with Step, Action, Data, Expected Result
            update_existing: Whether to update if exists
            title: Test case title (optional, defaults to summary)
            project_key: Optional Jira project key to tag this test case with
            feature_id: Optional feature identifier (e.g. an epic/story key used as feature anchor)
            feature_name: Optional human-readable feature name
            source: Where this test case originated - "ai_generated" (default, for
                test cases produced by the AI and approved/saved here) or "xray"
                (for test cases that already existed in Jira/Xray and were pulled
                in for context). Used to report how many of a story's stored test
                cases are AI-generated vs already linked in Jira.

        Returns:
            Dictionary with action performed
        """
        # Check if test case exists
        existing_created_at = None
        try:
            existing = self.test_cases.get(ids=[test_key], include=['metadatas'])
            exists = len(existing['ids']) > 0
            if exists and existing.get('metadatas'):
                old_meta = existing['metadatas'][0] or {}
                existing_created_at = old_meta.get('created_at') or old_meta.get('stored_at')
        except:
            exists = False

        if exists and not update_existing:
            return {'action': 'skipped', 'test_key': test_key}

        if exists and update_existing:
            # Delete old version
            self.test_cases.delete(ids=[test_key])

        # Clean text
        summary = self._clean_text(summary)
        # Use title if provided, otherwise use summary
        if title is None:
            title = summary
        else:
            title = self._clean_text(title)

        # Convert steps to formatted string
        steps_string = ""
        for step in steps:
            step_num = step.get('Step', 0)
            action = self._clean_text(step.get('Action', ''))
            data = self._clean_text(step.get('Data', ''))
            expected = self._clean_text(step.get('Expected Result', ''))

            # Format each step as a readable string
            steps_string += f"Step {step_num}:\n"
            steps_string += f" Action: {action}\n"
            if data:
                steps_string += f" Data: {data}\n"
            steps_string += f" Expected Result: {expected}\n"
            steps_string += "\n"

        # Remove trailing newline
        steps_string = steps_string.strip()

        # Also keep JSON version for programmatic access (stored separately)
        cleaned_steps = []
        for step in steps:
            cleaned_step = {
                'Step': step.get('Step', 0),
                'Action': self._clean_text(step.get('Action', '')),
                'Data': self._clean_text(step.get('Data', '')),
                'Expected Result': self._clean_text(step.get('Expected Result', ''))
            }
            cleaned_steps.append(cleaned_step)

        steps_json = json.dumps(cleaned_steps)

        # Prepare document (for embedding) - include title and all step text
        step_actions = ' '.join([s['Action'] for s in cleaned_steps if s['Action']])
        document = f"{title} {step_actions}"

        # Metadata - store steps as both string and JSON
        metadata = {
            "test_key": test_key,
            "test_case_key": test_key, # Also store as test_case_key for consistency
            "story_key": story_key,
            "title": title, # Add title
            "summary": summary,
            "step_count": str(len(steps)),
            "steps_string": steps_string, # ALL STEPS AS FORMATTED STRING!
            "steps_json": steps_json, # Also keep JSON for programmatic access
            "stored_at": datetime.now().isoformat(),
            # created_at is set once, the first time this test case is stored, and
            # preserved on every subsequent update - never overwritten on re-save.
            "created_at": existing_created_at or datetime.now().isoformat(),
            "source": source or "ai_generated",
            "preconditions": self._clean_text(preconditions) if preconditions else "",
            "priority": priority or "",
            "test_type": test_type or "",
        }

        # Tag with project/feature if provided
        if project_key:
            metadata["project_key"] = project_key
        if feature_id:
            metadata["feature_id"] = feature_id
        if feature_name:
            metadata["feature_name"] = self._clean_text(feature_name)

        # Add to collection
        self.test_cases.add(
            ids=[test_key],
            documents=[document],
            metadatas=[metadata]
        )

        action = 'updated' if exists else 'added'
        return {'action': action, 'test_key': test_key}

    def store_test_case(self, test_key: str, story_key: str, summary: str,
                       step_count: int, update_existing: bool = False) -> Dict:
        """Store a single test case without steps (legacy method)"""
        return self.store_test_case_with_steps(test_key, story_key, summary, [], update_existing)

    # Legacy method - steps are now stored as JSON in test case metadata
    def store_test_step(self, test_case_key: str, step_number: int,
                       action: str, expected_result: str, update_existing: bool = False) -> Dict:
        """Legacy method - steps are now stored as JSON in test case metadata"""
        return {'action': 'skipped', 'step_id': f"{test_case_key}_step_{step_number}",
                'note': 'Steps are now stored as JSON in test case metadata'}

    # ========== RETRIEVAL METHODS ==========

    def get_all_stories(self) -> List[Dict]:
        """Get all stories from stories collection, sorted newest-created first."""
        try:
            results = self.stories.get(include=['documents', 'metadatas'])

            stories = []
            if results and results['ids']:
                for idx, story_id in enumerate(results['ids']):
                    metadata = results['metadatas'][idx] if results['metadatas'] else {}
                    test_count = int(metadata.get('test_case_count', 0))
                    created_at = metadata.get('created_at') or metadata.get('stored_at') or ''

                    # Clean text when retrieving to fix any encoding issues
                    stories.append({
                        'id': story_id,
                        'story_key': metadata.get('story_key', ''),
                        'title': self._clean_text(metadata.get('title', metadata.get('summary', ''))),
                        'description': self._clean_text(metadata.get('description', '')),
                        'acceptance_criteria': self._clean_text(metadata.get('acceptance_criteria', '')),
                        'status': metadata.get('status', ''),
                        'priority': metadata.get('priority', ''),
                        'issue_type': metadata.get('issue_type', ''),
                        'test_case_count': metadata.get('test_case_count', '0'),
                        'has_test_cases': 'Yes' if test_count > 0 else 'No',
                        'created_at': created_at,
                        'created_at_display': self._format_created_at(created_at),
                    })

            # Newest created/stored story first; records without created_at (legacy,
            # pre-dating this field) sort to the end rather than being invented.
            stories.sort(key=lambda s: s['created_at'], reverse=True)
            return stories
        except Exception as e:
            print(f"Error getting stories: {e}")
            return []

    def get_all_test_cases_new(self) -> List[Dict]:
        """Get all test cases from test_cases collection with steps as both string
        and parsed JSON, sorted newest-created first."""
        try:
            results = self.test_cases.get(include=['documents', 'metadatas'])

            test_cases = []
            if results and results['ids']:
                for idx, tc_id in enumerate(results['ids']):
                    metadata = results['metadatas'][idx] if results['metadatas'] else {}

                    # Get steps string (formatted)
                    steps_string = metadata.get('steps_string', '')

                    # Parse steps from JSON (for backward compatibility and programmatic access)
                    steps_json = metadata.get('steps_json', '[]')
                    try:
                        steps = json.loads(steps_json) if steps_json else []
                    except:
                        steps = []

                    created_at = metadata.get('created_at') or metadata.get('stored_at') or ''

                    # Clean text when retrieving
                    test_cases.append({
                        'id': self._normalize_test_id(tc_id),
                        'test_key': self._normalize_test_id(metadata.get('test_key', '')),
                        'test_case_key': self._normalize_test_id(metadata.get('test_case_key', '')), # Add test_case_key
                        'story_key': metadata.get('story_key', ''),
                        'title': self._clean_text(metadata.get('title', '')), # Add title
                        'summary': self._clean_text(metadata.get('summary', '')),
                        'preconditions': self._clean_text(metadata.get('preconditions', '')),
                        'priority': metadata.get('priority', ''),
                        'test_type': metadata.get('test_type', ''),
                        'step_count': metadata.get('step_count', '0'),
                        'steps_string': steps_string, # Formatted string
                        'steps': steps, # Parsed steps list (for backward compatibility)
                        'created_at': created_at,
                        'created_at_display': self._format_created_at(created_at),
                    })

            # Newest created test case first; legacy records without created_at sort last.
            test_cases.sort(key=lambda t: t['created_at'], reverse=True)
            return test_cases
        except Exception as e:
            print(f"Error getting test cases: {e}")
            return []

    def get_all_test_steps_new(self) -> List[Dict]:
        """Get all test steps from all test cases (steps are in JSON metadata),
        ordered by newest test case first, then by step number ascending within
        each test case."""
        all_steps = []
        try:
            # get_all_test_cases_new() already sorts newest-created first.
            test_cases = self.get_all_test_cases_new()
            for tc in test_cases:
                # Use test_case_key if available, otherwise fall back to test_key or id
                test_key = tc.get('test_case_key') or tc.get('test_key') or tc.get('id', '')
                steps = sorted(tc.get('steps', []), key=lambda s: s.get('Step', 0))
                for step in steps:
                    all_steps.append({
                        'test_case_key': test_key,
                        'story_key': tc.get('story_key', ''),
                        'step_number': step.get('Step', 0),
                        'action': step.get('Action', ''),
                        'data': step.get('Data', ''),
                        'expected_result': step.get('Expected Result', ''),
                        'created_at': tc.get('created_at', ''),
                        'created_at_display': tc.get('created_at_display', 'N/A'),
                    })
        except Exception as e:
            print(f"Error getting test steps: {e}")

        return all_steps

    def get_test_cases_by_story(self, story_key: str) -> List[Dict]:
        """Get all test cases for a specific story with steps as both string and
        parsed JSON, sorted newest-created first (so freshly approved/saved test
        cases show up at the top instead of in ChromaDB's arbitrary return order)."""
        results = self.test_cases.get(
            where={"story_key": story_key},
            include=['documents', 'metadatas']
        )

        test_cases = []
        if results and results['ids']:
            for idx, tc_id in enumerate(results['ids']):
                metadata = results['metadatas'][idx] if results['metadatas'] else {}

                # Get steps string (formatted)
                steps_string = metadata.get('steps_string', '')

                # Parse steps from JSON
                steps_json = metadata.get('steps_json', '[]')
                try:
                    steps = json.loads(steps_json) if steps_json else []
                except:
                    steps = []

                created_at = metadata.get('created_at', '')
                test_cases.append({
                    'id': tc_id,
                    'test_key': metadata.get('test_key', ''),
                    'test_case_key': metadata.get('test_case_key', ''),
                    'story_key': metadata.get('story_key', ''),
                    'title': metadata.get('title', ''), # Add title
                    'summary': metadata.get('summary', ''),
                    'step_count': metadata.get('step_count', '0'),
                    'steps_string': steps_string, # Formatted string
                    'steps': steps, # Parsed steps list
                    'source': metadata.get('source', 'ai_generated'), # 'ai_generated' or 'xray'
                    'created_at': created_at,
                    'created_at_display': self._format_created_at(created_at),
                })

        # Newest created/saved test case first; records without created_at
        # (legacy, pre-dating this field) sort to the end.
        test_cases.sort(key=lambda t: t['created_at'], reverse=True)
        return test_cases

    def get_story_by_key(self, story_key: str) -> Optional[Dict]:
        """Get a single story by its story_key, if it already exists in storage"""
        try:
            results = self.stories.get(ids=[story_key], include=['metadatas'])
            if results and results['ids'] and len(results['ids']) > 0:
                metadata = results['metadatas'][0] if results['metadatas'] else {}
                test_count = int(metadata.get('test_case_count', 0))
                story_data = dict(metadata)
                story_data['has_test_cases'] = 'Yes' if test_count > 0 else 'No'
                return story_data
            return None
        except Exception as e:
            print(f"Error getting story by key {story_key}: {e}")
            return None

    def get_test_case_by_key(self, test_key: str) -> Optional[Dict]:
        """Get a single test case by its key with steps as both string and parsed JSON"""
        try:
            results = self.test_cases.get(
                ids=[test_key],
                include=['documents', 'metadatas']
            )

            if results and results['ids'] and len(results['ids']) > 0:
                metadata = results['metadatas'][0] if results['metadatas'] else {}

                # Get steps string (formatted)
                steps_string = metadata.get('steps_string', '')

                # Parse steps from JSON
                steps_json = metadata.get('steps_json', '[]')
                try:
                    steps = json.loads(steps_json) if steps_json else []
                except:
                    steps = []

                return {
                    'id': results['ids'][0],
                    'test_key': metadata.get('test_key', ''),
                    'test_case_key': metadata.get('test_case_key', ''),
                    'story_key': metadata.get('story_key', ''),
                    'title': metadata.get('title', ''), # Add title
                    'summary': metadata.get('summary', ''),
                    'step_count': metadata.get('step_count', '0'),
                    'steps_string': steps_string, # Formatted string
                    'steps': steps, # Parsed steps list
                    'source': metadata.get('source', 'ai_generated'), # 'ai_generated' or 'xray'
                }
        except Exception as e:
            print(f"Error getting test case {test_key}: {e}")

        return None

    def get_steps_by_test_case(self, test_case_key: str) -> List[Dict]:
        """Get all steps for a specific test case (from JSON in metadata)"""
        test_case = self.get_test_case_by_key(test_case_key)
        if test_case:
            return test_case.get('steps', [])
        return []

    def search_similar_stories(self, query: str, n_results: int = 5, project_key: str = None) -> List[Dict]:
        """Search for similar stories using vector similarity. If project_key is
        given, the search is restricted to stories tagged under that project."""
        query_kwargs = {"query_texts": [query], "n_results": n_results}
        if project_key:
            query_kwargs["where"] = {"project_key": project_key.upper()}

        results = self.stories.query(**query_kwargs)

        matches = []
        if results and results['documents']:
            for idx in range(len(results['documents'][0])):
                metadata = results['metadatas'][0][idx] if results['metadatas'] else {}
                distance = results['distances'][0][idx] if results['distances'] else 0

                matches.append({
                    'story_key': metadata.get('story_key', ''),
                    'summary': metadata.get('summary', ''),
                    'title': metadata.get('summary', ''), # Alias for summary
                    'description': metadata.get('description', ''),
                    'test_case_count': metadata.get('test_case_count', '0'),
                    'similarity_score': 1 - distance
                })

        return matches

    # ========== STATISTICS ==========

    def get_statistics(self) -> Dict:
        """Get storage statistics for 2-collection architecture"""
        try:
            stories_count = self.stories.count()
            if stories_count is None:
                stories_count = 0
        except:
            stories_count = 0

        try:
            test_cases_count = self.test_cases.count()
            if test_cases_count is None:
                test_cases_count = 0
        except:
            test_cases_count = 0

        # Count total steps from all test cases
        total_steps = 0
        try:
            all_tests = self.get_all_test_cases_new()
            total_steps = sum(int(tc.get('step_count', 0)) for tc in all_tests)
        except:
            total_steps = 0

        return {
            'total_stories': stories_count if stories_count is not None else 0,
            'total_test_cases': test_cases_count if test_cases_count is not None else 0,
            'total_test_steps': total_steps,
            'collection_name': '2-Collection (Stories, Test Cases with Steps as JSON)'
        }

    def clear_all_collections(self):
        """Clear all collections (Stories and Test Cases)"""
        try:
            # Delete all collections
            self.client.delete_collection(name="stories")
            self.client.delete_collection(name="test_cases_v2")

            # Recreate collections
            self.stories = self.client.get_or_create_collection(
                name="stories",
                metadata={"description": "JIRA Stories"}
            )

            self.test_cases = self.client.get_or_create_collection(
                name="test_cases_v2",
                metadata={"description": "Test Cases with steps as JSON in metadata"}
            )

            print(" All collections cleared (Stories, Test Cases)")
        except Exception as e:
            print(f"Error clearing collections: {e}")

    # ========== EPIC OPERATIONS ==========

    def store_epic(self, epic_key: str, epic_name: str,
                   description: str = "", status: str = "Active",
                   project_key: str = None, story_count: int = None) -> bool:
        """Store epic in ChromaDB"""
        try:
            cleaned_desc = self._clean_text(description)
            document = f"{epic_name} {cleaned_desc}"

            existing = self.get_epic(epic_key)

            metadata = {
                "epic_key": epic_key,
                "epic_name": epic_name,
                "description": cleaned_desc,
                "status": status,
                "story_count": str(story_count) if story_count is not None else (existing.get("story_count", "0") if existing else "0"),
                "test_case_count": existing.get("test_case_count", "0") if existing else "0",
                "created_date": existing.get("created_date", datetime.now().isoformat()) if existing else datetime.now().isoformat(),
                "last_updated": datetime.now().isoformat()
            }
            if project_key:
                metadata["project_key"] = project_key
            elif existing and existing.get("project_key"):
                metadata["project_key"] = existing["project_key"]

            self.epics.upsert(
                ids=[f"epic_{epic_key}"],
                metadatas=[metadata],
                documents=[document]
            )
            return True
        except Exception as e:
            print(f"Error storing epic {epic_key}: {e}")
            return False

    def update_epic_counts(self, epic_key: str,
                          story_count: int = None,
                          test_case_count: int = None) -> bool:
        """Update epic story and test counts"""
        try:
            epic = self.get_epic(epic_key)
            if epic:
                if story_count is not None:
                    epic['story_count'] = str(story_count)
                if test_case_count is not None:
                    epic['test_case_count'] = str(test_case_count)
                epic['last_updated'] = datetime.now().isoformat()

                self.epics.update(
                    ids=[f"epic_{epic_key}"],
                    metadatas=[epic]
                )
                return True
            return False
        except Exception as e:
            print(f"Error updating epic counts: {e}")
            return False

    def get_epic(self, epic_key: str) -> Optional[Dict]:
        """Get epic by key"""
        try:
            results = self.epics.get(
                ids=[f"epic_{epic_key}"]
            )
            if results and results['metadatas'] and len(results['metadatas']) > 0:
                return results['metadatas'][0]
            return None
        except Exception as e:
            print(f"Error getting epic: {e}")
            return None

    def get_all_epics(self) -> List[Dict]:
        """Get all epics"""
        try:
            results = self.epics.get()
            return results['metadatas'] if results and results['metadatas'] else []
        except Exception as e:
            print(f"Error getting all epics: {e}")
            return []

    def store_epics_batch(self, epics: List[Dict], project_key: str = None) -> bool:
        """Store multiple epics in a single upsert call.

        Used when first importing a project's epics from Jira, where calling
        store_epic() once per epic would trigger a separate embedding-
        generation round trip per epic (N calls). This builds every epic's
        metadata/document up front and writes them all in one batched
        upsert, which embeds the whole batch in a single pass.

        Each item in `epics` is expected to have keys: epic_key, epic_name,
        description (optional), status (optional), story_count (optional).
        """
        if not epics:
            return True
        try:
            ids, metadatas, documents = [], [], []
            now = datetime.now().isoformat()
            for epic in epics:
                epic_key = epic.get("epic_key", "")
                if not epic_key:
                    continue
                epic_name = epic.get("epic_name", epic_key)
                description = epic.get("description", "") or ""
                cleaned_desc = self._clean_text(description)
                status = epic.get("status", "To Do")
                story_count = epic.get("story_count")

                metadata = {
                    "epic_key": epic_key,
                    "epic_name": epic_name,
                    "description": cleaned_desc,
                    "status": status,
                    "story_count": str(story_count) if story_count is not None else "0",
                    "test_case_count": "0",
                    "created_date": now,
                    "last_updated": now,
                }
                proj = epic.get("project_key", project_key)
                if proj:
                    metadata["project_key"] = proj

                ids.append(f"epic_{epic_key}")
                metadatas.append(metadata)
                documents.append(f"{epic_name} {cleaned_desc}")

            if not ids:
                return True

            self.epics.upsert(ids=ids, metadatas=metadatas, documents=documents)
            return True
        except Exception as e:
            print(f"Error batch-storing epics: {e}")
            return False

    def get_epics_by_project(self, project_key: str) -> List[Dict]:
        """Get all epics (features) stored for a specific project"""
        try:
            results = self.epics.get(where={"project_key": project_key})
            return results['metadatas'] if results and results['metadatas'] else []
        except Exception as e:
            print(f"Error getting epics for project {project_key}: {e}")
            return []

    def delete_epics_by_project(self, project_key: str) -> bool:
        """Delete all cached epics for a project, forcing a fresh fetch from Jira next time."""
        try:
            self.epics.delete(where={"project_key": project_key})
            return True
        except Exception as e:
            print(f"Error deleting epics for project {project_key}: {e}")
            return False

    def delete_stories_by_epic(self, epic_key: str) -> bool:
        """Delete all cached stories tagged with an epic_key, forcing a fresh
        fetch from Jira next time that feature is opened."""
        try:
            self.stories.delete(where={"epic_key": epic_key})
            return True
        except Exception as e:
            print(f"Error deleting stories for epic {epic_key}: {e}")
            return False

    def delete_test_cases_by_epic(self, epic_key: str) -> bool:
        """Delete all cached test cases tagged with an epic_key, forcing a
        fresh fetch from Xray next time that feature is opened."""
        try:
            self.test_cases.delete(where={"epic_key": epic_key})
            return True
        except Exception as e:
            print(f"Error deleting test cases for epic {epic_key}: {e}")
            return False

    # ========== FEATURE OPERATIONS ==========
    # A "feature" groups stories and test cases under a Project, so users can
    # organize related stories/test cases (e.g. "Checkout Flow") and view them
    # together regardless of which individual story/epic they came from.

    def store_feature(self, feature_id: str, project_key: str, feature_name: str,
                      description: str = "") -> bool:
        """Create or update a feature record under a project.

        Args:
            feature_id: Unique identifier for the feature (e.g. the seed story/epic key
                        used to create it, or a generated id)
            project_key: Jira project key this feature belongs to (e.g. 'AGRDIG')
            feature_name: Human-readable feature name (e.g. 'Checkout Flow')
            description: Optional free-text description of the feature
        """
        try:
            cleaned_name = self._clean_text(feature_name)
            cleaned_desc = self._clean_text(description)
            document = f"{cleaned_name} {cleaned_desc}"

            existing = self.get_feature(feature_id)

            self.features.upsert(
                ids=[feature_id],
                metadatas=[{
                    "feature_id": feature_id,
                    "project_key": project_key,
                    "feature_name": cleaned_name,
                    "description": cleaned_desc,
                    "story_count": existing.get("story_count", "0") if existing else "0",
                    "test_case_count": existing.get("test_case_count", "0") if existing else "0",
                    "created_date": existing.get("created_date", datetime.now().isoformat()) if existing else datetime.now().isoformat(),
                    "last_updated": datetime.now().isoformat()
                }],
                documents=[document]
            )
            return True
        except Exception as e:
            print(f"Error storing feature {feature_id}: {e}")
            return False

    def get_or_create_feature(self, project_key: str, feature_name: str,
                              description: str = "") -> Optional[str]:
        """Look up a feature by name under a project, creating it if it doesn't exist.

        Args:
            project_key: Jira project key (e.g. 'AGRDIG')
            feature_name: Human-readable feature name (e.g. 'Checkout Flow')
            description: Optional description used only when creating a new feature

        Returns:
            feature_id if project_key and feature_name are provided, else None
        """
        if not project_key or not feature_name or not feature_name.strip():
            return None

        feature_name = feature_name.strip()
        matching_feature = next(
            (f for f in self.get_features_by_project(project_key)
             if f.get('feature_name', '').lower() == feature_name.lower()),
            None
        )
        if matching_feature:
            return matching_feature.get('feature_id')

        import re as _re
        slug = _re.sub(r'[^a-z0-9]+', '-', feature_name.lower()).strip('-')
        feature_id = f"{project_key}-{slug}"
        self.store_feature(feature_id, project_key, feature_name, description)
        return feature_id

    def get_feature(self, feature_id: str) -> Optional[Dict]:
        """Get a single feature by its id"""
        try:
            results = self.features.get(ids=[feature_id])
            if results and results['metadatas'] and len(results['metadatas']) > 0:
                return results['metadatas'][0]
            return None
        except Exception as e:
            print(f"Error getting feature {feature_id}: {e}")
            return None

    def get_all_features(self) -> List[Dict]:
        """Get all features across all projects"""
        try:
            results = self.features.get()
            return results['metadatas'] if results and results['metadatas'] else []
        except Exception as e:
            print(f"Error getting all features: {e}")
            return []

    def get_features_by_project(self, project_key: str) -> List[Dict]:
        """Get all features for a specific project"""
        try:
            results = self.features.get(where={"project_key": project_key})
            return results['metadatas'] if results and results['metadatas'] else []
        except Exception as e:
            print(f"Error getting features for project {project_key}: {e}")
            return []

    def update_feature_counts(self, feature_id: str) -> bool:
        """Recompute and persist story_count/test_case_count for a feature
        based on the stories/test cases currently tagged with it."""
        try:
            feature = self.get_feature(feature_id)
            if not feature:
                return False

            stories = self.get_stories_by_feature(feature_id)
            test_cases = self.get_test_cases_by_feature(feature_id)

            feature['story_count'] = str(len(stories))
            feature['test_case_count'] = str(len(test_cases))
            feature['last_updated'] = datetime.now().isoformat()

            self.features.update(ids=[feature_id], metadatas=[feature])
            return True
        except Exception as e:
            print(f"Error updating feature counts for {feature_id}: {e}")
            return False

    def get_stories_by_feature(self, feature_id: str) -> List[Dict]:
        """Get all stories tagged with a specific feature_id"""
        try:
            results = self.stories.get(
                where={"feature_id": feature_id},
                include=['metadatas']
            )

            stories = []
            if results and results['metadatas']:
                for metadata in results['metadatas']:
                    test_count = int(metadata.get('test_case_count', 0))
                    story_data = dict(metadata)
                    story_data['has_test_cases'] = 'Yes' if test_count > 0 else 'No'
                    stories.append(story_data)

            return stories
        except Exception as e:
            print(f"Error getting stories by feature: {e}")
            return []

    def get_stories_by_feature_name(self, feature_name: str, project_key: str = None) -> List[Dict]:
        """Get all stories tagged with a specific feature_name (case-insensitive exact
        match on the cleaned name). Useful when the caller only has a feature name,
        not an id. If project_key is given, results are further restricted to that
        project."""
        try:
            cleaned_name = self._clean_text(feature_name).lower()
            if not cleaned_name:
                return []

            results = self.stories.get(include=['metadatas'])

            stories = []
            if results and results['metadatas']:
                for metadata in results['metadatas']:
                    if metadata.get('feature_name', '').lower()!= cleaned_name:
                        continue
                    if project_key and metadata.get('project_key', '').upper()!= project_key.upper():
                        continue
                    test_count = int(metadata.get('test_case_count', 0))
                    story_data = dict(metadata)
                    story_data['has_test_cases'] = 'Yes' if test_count > 0 else 'No'
                    stories.append(story_data)

            return stories
        except Exception as e:
            print(f"Error getting stories by feature name: {e}")
            return []

    def get_test_cases_by_feature_name(self, feature_name: str, project_key: str = None) -> List[Dict]:
        """Get all test cases tagged with a specific feature_name (case-insensitive
        exact match), with steps parsed. If project_key is given, results are further
        restricted to that project."""
        try:
            cleaned_name = self._clean_text(feature_name).lower()
            if not cleaned_name:
                return []

            results = self.test_cases.get(include=['metadatas'])

            test_cases = []
            if results and results['metadatas']:
                for metadata in results['metadatas']:
                    if metadata.get('feature_name', '').lower()!= cleaned_name:
                        continue
                    if project_key and metadata.get('project_key', '').upper()!= project_key.upper():
                        continue
                    steps_json = metadata.get('steps_json', '[]')
                    try:
                        steps = json.loads(steps_json) if steps_json else []
                    except Exception:
                        steps = []

                    tc_data = dict(metadata)
                    tc_data['steps'] = steps
                    test_cases.append(tc_data)

            return test_cases
        except Exception as e:
            print(f"Error getting test cases by feature name: {e}")
            return []

    def get_test_cases_by_feature(self, feature_id: str) -> List[Dict]:
        """Get all test cases tagged with a specific feature_id, with steps parsed"""
        try:
            results = self.test_cases.get(
                where={"feature_id": feature_id},
                include=['metadatas']
            )

            test_cases = []
            if results and results['metadatas']:
                for metadata in results['metadatas']:
                    steps_json = metadata.get('steps_json', '[]')
                    try:
                        steps = json.loads(steps_json) if steps_json else []
                    except Exception:
                        steps = []

                    tc_data = dict(metadata)
                    tc_data['steps'] = steps
                    test_cases.append(tc_data)

            return test_cases
        except Exception as e:
            print(f"Error getting test cases by feature: {e}")
            return []

    # ========== BULK IMPORT OPERATIONS ==========

    def create_import_record(self, import_id: str, epic_key: str,
                            import_type: str = "epic_bulk") -> bool:
        """Create import tracking record"""
        try:
            self.bulk_imports.add(
                ids=[import_id],
                metadatas=[{
                    "import_id": import_id,
                    "epic_key": epic_key,
                    "import_type": import_type,
                    "status": "in_progress",
                    "started_at": datetime.now().isoformat(),
                    "stories_imported": "0",
                    "test_cases_imported": "0",
                    "errors": "[]"
                }],
                documents=[f"Bulk import of epic {epic_key} started"]
            )
            return True
        except Exception as e:
            print(f"Error creating import record: {e}")
            return False

    def update_import_progress(self, import_id: str,
                              stories_count: int = None,
                              tests_count: int = None,
                              errors: List[str] = None) -> bool:
        """Update import progress"""
        try:
            record = self.bulk_imports.get(ids=[import_id])
            if record and record['metadatas'] and len(record['metadatas']) > 0:
                metadata = record['metadatas'][0]

                if stories_count is not None:
                    metadata['stories_imported'] = str(stories_count)
                if tests_count is not None:
                    metadata['test_cases_imported'] = str(tests_count)
                if errors is not None:
                    metadata['errors'] = json.dumps(errors)

                self.bulk_imports.update(
                    ids=[import_id],
                    metadatas=[metadata]
                )
                return True
            return False
        except Exception as e:
            print(f"Error updating import progress: {e}")
            return False

    def complete_import_record(self, import_id: str,
                              stories: int = None,
                              tests: int = None,
                              status: str = "completed",
                              errors: List[str] = None) -> bool:
        """Mark import as complete"""
        try:
            record = self.bulk_imports.get(ids=[import_id])
            if record and record['metadatas'] and len(record['metadatas']) > 0:
                metadata = record['metadatas'][0]
                metadata['status'] = status
                metadata['completed_at'] = datetime.now().isoformat()

                if stories is not None:
                    metadata['stories_imported'] = str(stories)
                if tests is not None:
                    metadata['test_cases_imported'] = str(tests)
                if errors is not None:
                    metadata['errors'] = json.dumps(errors)

                # Calculate duration
                start = datetime.fromisoformat(metadata['started_at'])
                end = datetime.now()
                metadata['duration_seconds'] = str(int((end - start).total_seconds()))

                self.bulk_imports.update(
                    ids=[import_id],
                    metadatas=[metadata],
                    documents=[f"Bulk import {status} with {metadata['stories_imported']} stories and {metadata['test_cases_imported']} tests"]
                )
                return True
            return False
        except Exception as e:
            print(f"Error completing import record: {e}")
            return False

    def get_import_record(self, import_id: str) -> Optional[Dict]:
        """Get import record by ID"""
        try:
            results = self.bulk_imports.get(ids=[import_id])
            if results and results['metadatas'] and len(results['metadatas']) > 0:
                return results['metadatas'][0]
            return None
        except Exception as e:
            print(f"Error getting import record: {e}")
            return None

    def get_all_imports(self) -> List[Dict]:
        """Get all import records"""
        try:
            results = self.bulk_imports.get()
            return results['metadatas'] if results and results['metadatas'] else []
        except Exception as e:
            print(f"Error getting all imports: {e}")
            return []

    # ========== ENHANCED STORY OPERATIONS ==========

    def store_story_with_epic(self, epic_key: str, story_key: str,
                             summary: str, description: str, **kwargs) -> bool:
        """Store story with epic linkage"""
        try:
            # Add epic_key to the metadata
            return self.store_story(
                story_key=story_key,
                summary=summary,
                description=description,
                epic_key=epic_key,
                imported_date=datetime.now().isoformat(),
                **kwargs
            )
        except Exception as e:
            print(f"Error storing story with epic: {e}")
            return False

    def get_stories_by_epic(self, epic_key: str) -> List[Dict]:
        """Get all stories for an epic with has_test_cases field"""
        try:
            results = self.stories.get(
                where={"epic_key": epic_key},
                include=['metadatas']
            )

            stories = []
            if results and results['metadatas']:
                for metadata in results['metadatas']:
                    test_count = int(metadata.get('test_case_count', 0))
                    story_data = dict(metadata)
                    story_data['has_test_cases'] = 'Yes' if test_count > 0 else 'No'
                    stories.append(story_data)

            return stories
        except Exception as e:
            print(f"Error getting stories by epic: {e}")
            return []

    def get_stories_without_tests(self, epic_key: str = None) -> List[Dict]:
        """Get stories that have no test cases"""
        try:
            where_clause = {"test_case_count": "0"}
            if epic_key:
                where_clause["epic_key"] = epic_key

            results = self.stories.get(where=where_clause)
            return results['metadatas'] if results and results['metadatas'] else []
        except Exception as e:
            print(f"Error getting stories without tests: {e}")
            return []

    # ========== ENHANCED TEST CASE OPERATIONS ==========

    def store_test_case_with_epic(self, epic_key: str,
                                   source: str = "xray",
                                   **test_data) -> bool:
        """Store test case with epic and source tracking"""
        try:
            # Build metadata for test case
            metadata = {
                "test_case_key": test_data.get('test_case_key'),
                "story_key": test_data.get('story_key'),
                "epic_key": epic_key,
                "title": test_data.get('title', ''),
                "source": source,
                "imported_date": datetime.now().isoformat()
            }

            # Handle steps
            steps = test_data.get('steps', [])
            if steps:
                # Store as JSON
                metadata['steps_json'] = json.dumps(steps)

                # Store as formatted string
                steps_string = self._format_steps_as_string(steps)
                metadata['steps_string'] = steps_string

                metadata['step_count'] = str(len(steps))

            # Add any additional metadata
            for key in ['test_execution_id', 'status']:
                if key in test_data:
                    metadata[key] = str(test_data[key])

            # Tag with project/feature if provided
            if test_data.get('project_key'):
                metadata['project_key'] = test_data['project_key']
            if test_data.get('feature_id'):
                metadata['feature_id'] = test_data['feature_id']
            if test_data.get('feature_name'):
                metadata['feature_name'] = self._clean_text(test_data['feature_name'])

            # Create document for embedding
            document = f"{metadata['title']} " + " ".join([
                f"{step.get('Action', '')} {step.get('Data', '')} {step.get('Expected Result', '')}"
                for step in steps
            ])

            self.test_cases.upsert(
                ids=[test_data['test_case_key']],
                metadatas=[metadata],
                documents=[document]
            )
            return True
        except Exception as e:
            print(f"Error storing test case with epic: {e}")
            return False

    def _format_steps_as_string(self, steps: List[Dict]) -> str:
        """Format steps as human-readable string"""
        if not steps:
            return ""

        formatted = []
        for step in steps:
            step_num = step.get('Step', '')
            action = step.get('Action', '')
            data = step.get('Data', '')
            expected = step.get('Expected Result', '')

            step_text = f"Step {step_num}:\n"
            step_text += f" Action: {action}\n"
            if data:
                step_text += f" Data: {data}\n"
            step_text += f" Expected Result: {expected}\n"
            formatted.append(step_text)

        return "\n".join(formatted)

    def get_test_cases_by_epic(self, epic_key: str) -> List[Dict]:
        """Get all test cases for an epic"""
        try:
            results = self.test_cases.get(
                where={"epic_key": epic_key}
            )

            # Parse steps_json back to list
            if results and results['metadatas']:
                for metadata in results['metadatas']:
                    if 'steps_json' in metadata:
                        try:
                            metadata['steps'] = json.loads(metadata['steps_json'])
                        except:
                            metadata['steps'] = []

            return results['metadatas'] if results and results['metadatas'] else []
        except Exception as e:
            print(f"Error getting test cases by epic: {e}")
            return []

    def get_epic_story_stats_by_project(self, epic_keys: List[str]) -> Dict[str, Dict]:
        """Get story-count/coverage stats for many epics in a single query.

        Used for the project -> features list screen, where computing stats
        per epic via get_statistics_by_epic() would issue 2 ChromaDB `.get()`
        calls per epic (N+1 local queries). This fetches every story for all
        given epics in one `.get()` call (filtered by epic_key `$in`) and
        groups the results in Python, so the whole project's feature list
        costs exactly one ChromaDB query regardless of epic count.

        Coverage here is derived from each story's own `test_case_count`
        metadata field (already stored on the story), so it doesn't need to
        separately query the test_cases collection at all.

        Returns:
            Dict mapping epic_key -> {'total_stories': int, 'stories_with_tests': int}
            Epics with no stories are omitted (treat as total_stories=0).
        """
        stats_by_epic: Dict[str, Dict] = {}
        if not epic_keys:
            return stats_by_epic
        try:
            results = self.stories.get(
                where={"epic_key": {"$in": epic_keys}},
                include=['metadatas']
            )
            metadatas = results['metadatas'] if results and results.get('metadatas') else []
            for metadata in metadatas:
                epic_key = metadata.get('epic_key')
                if not epic_key:
                    continue
                entry = stats_by_epic.setdefault(epic_key, {'total_stories': 0, 'stories_with_tests': 0})
                entry['total_stories'] += 1
                if int(metadata.get('test_case_count', 0) or 0) > 0:
                    entry['stories_with_tests'] += 1
        except Exception as e:
            print(f"Error getting bulk epic story stats: {e}")
        return stats_by_epic

    def get_statistics_by_epic(self, epic_key: str) -> Dict:
        """Get statistics for a specific epic"""
        try:
            stories = self.get_stories_by_epic(epic_key)
            tests = self.get_test_cases_by_epic(epic_key)

            stories_with_tests = len([
                s for s in stories
                if int(s.get('test_case_count', '0')) > 0
            ])
            stories_without_tests = len(stories) - stories_with_tests

            avg_tests = round(len(tests) / len(stories), 2) if stories else 0

            return {
                'epic_key': epic_key,
                'total_stories': len(stories),
                'total_test_cases': len(tests),
                'stories_with_tests': stories_with_tests,
                'stories_without_tests': stories_without_tests,
                'avg_tests_per_story': avg_tests
            }
        except Exception as e:
            print(f"Error getting epic statistics: {e}")
            return {
                'epic_key': epic_key,
                'total_stories': 0,
                'total_test_cases': 0,
                'stories_with_tests': 0,
                'stories_without_tests': 0,
                'avg_tests_per_story': 0
            }
