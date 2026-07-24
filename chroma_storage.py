"""
ChromaDB Storage for Test Cases
Stores JIRA Stories, Test Cases, and Test Steps in separate collections
New 3-Collection Architecture for better organization and querying
"""
import chromadb
from chromadb.config import Settings
from typing import List, Dict, Optional
import json
from datetime import datetime
import html
import re


class ChromaTestCaseStorage:
    """Storage manager for test cases in ChromaDB with 3-collection architecture"""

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
            'â€¢': '•',  # This is THE EXACT pattern you're seeing!
            '\u2022': '•',
            'â— ': '•',
            'â—\u008f': '•',

            # Dashes
            'â€"': '—',  # Em dash
            'â€"': '–',  # En dash
            'â€"': '−',  # Minus
            '\u2013': '–',  # En dash
            '\u2014': '—',  # Em dash
            '\u2212': '−',  # Minus

            # Quotes
            'â€˜': ''',  # Left single quote
            'â€™': ''',  # Right single quote
            'â€œ': '"',  # Left double quote
            'â€': '"',   # Right double quote
            '\u2018': ''',  # Left single quote
            '\u2019': ''',  # Right single quote
            '\u201c': '"',  # Left double quote
            '\u201d': '"',  # Right double quote

            # Ellipsis
            'â€¦': '…',
            '\u2026': '…',

            # Spaces
            '\u00a0': ' ',  # Non-breaking space
            '\xa0': ' ',    # Non-breaking space (another form)
            '\u202f': ' ',  # Narrow no-break space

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
            '\u200b': '',  # Zero-width space
            '\ufeff': '',  # BOM character
            '\u00ad': '',  # Soft hyphen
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
                    pass  # If it fails, keep the original
        except:
            pass

        # Remove any remaining invalid UTF-8 sequences
        text = text.encode('utf-8', errors='ignore').decode('utf-8', errors='ignore')

        # Clean up multiple spaces but preserve newlines
        text = re.sub(r'[ \t]+', ' ', text)  # Only clean spaces/tabs, not all whitespace

        return text.strip()

    def __init__(self, persist_directory: str = "./chroma_db"):
        """Initialize ChromaDB client with 3 collections"""
        try:
            self.client = chromadb.PersistentClient(path=persist_directory)
        except:
            # Fallback to old method if PersistentClient not available
            self.client = chromadb.Client(Settings(
                chroma_db_impl="duckdb+parquet",
                persist_directory=persist_directory,
                anonymized_telemetry=False
            ))

        # Create or get 3 separate collections
        self.stories = self.client.get_or_create_collection(
            name="stories",
            metadata={"description": "JIRA Stories"}
        )

        self.test_cases = self.client.get_or_create_collection(
            name="test_cases",
            metadata={"description": "Test Cases linked to Stories"}
        )

        self.test_steps = self.client.get_or_create_collection(
            name="test_steps",
            metadata={"description": "Individual Test Steps"}
        )

    # ========== NEW 3-COLLECTION METHODS ==========

    def store_complete_story_with_tests(self, story_key: str, story_summary: str,
                                        story_description: str, test_cases_list: List[Dict],
                                        update_existing: bool = False,
                                        progress_callback=None, status_callback=None) -> Dict:
        """
        Store complete story with test cases and steps in 3 separate collections

        Args:
            story_key: JIRA story key (e.g., 'EAG-3306')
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
        print(f"📦 Storing Story with Test Cases (3-Collection Architecture)")

        stats = {
            'story_added': 0,
            'test_cases_added': 0,
            'test_steps_added': 0,
            'story_updated': 0,
            'test_cases_updated': 0,
            'test_steps_updated': 0
        }

        # 1. Store Story (0-20%)
        if status_callback:
            status_callback("📚 Storing Story...")
        if progress_callback:
            progress_callback(0.1)

        print("📚 Storing Story... ", end='', flush=True)
        story_start = time.time()
        story_result = self.store_story(story_key, story_summary, story_description,
                                        len(test_cases_list), update_existing)
        story_time = time.time() - story_start
        print(f"✓ ({story_time:.2f}s)")

        if story_result['action'] == 'added':
            stats['story_added'] = 1
        elif story_result['action'] == 'updated':
            stats['story_updated'] = 1

        if progress_callback:
            progress_callback(0.2)

        # 2. Store Test Cases (20-60%)
        if status_callback:
            status_callback(f"📋 Storing {len(test_cases_list)} Test Cases...")
        if progress_callback:
            progress_callback(0.3)

        print("📋 Storing Test Cases... ", end='', flush=True)
        tc_start = time.time()
        for idx, test_case in enumerate(test_cases_list):
            test_key = test_case.get('key', test_case.get('id', ''))
            title = test_case.get('title', '')
            steps = test_case.get('steps', [])

            # Store test case
            tc_result = self.store_test_case(test_key, story_key, title, len(steps), update_existing)
            if tc_result['action'] == 'added':
                stats['test_cases_added'] += 1
            elif tc_result['action'] == 'updated':
                stats['test_cases_updated'] += 1

            # Update progress (20% to 60%)
            if progress_callback and len(test_cases_list) > 0:
                progress = 0.2 + (0.4 * (idx + 1) / len(test_cases_list))
                progress_callback(progress)

        tc_time = time.time() - tc_start
        print(f"✓ ({tc_time:.2f}s)")

        # 3. Store Test Steps (60-100%)
        if status_callback:
            total_steps = sum(len(tc.get('steps', [])) for tc in test_cases_list)
            status_callback(f"📝 Storing {total_steps} Test Steps...")
        if progress_callback:
            progress_callback(0.65)

        print("📝 Storing Test Steps... ", end='', flush=True)
        steps_start = time.time()

        all_steps_count = 0
        total_steps_count = sum(len(tc.get('steps', [])) for tc in test_cases_list)

        for test_case in test_cases_list:
            test_key = test_case.get('key', test_case.get('id', ''))
            steps = test_case.get('steps', [])

            # Store test steps
            for step in steps:
                step_result = self.store_test_step(
                    test_key,
                    step.get('Step', 0),
                    step.get('Action', ''),
                    step.get('Expected Result', ''),
                    update_existing
                )
                if step_result['action'] == 'added':
                    stats['test_steps_added'] += 1
                elif step_result['action'] == 'updated':
                    stats['test_steps_updated'] += 1

                # Update progress (60% to 100%)
                all_steps_count += 1
                if progress_callback and total_steps_count > 0:
                    progress = 0.6 + (0.4 * all_steps_count / total_steps_count)
                    progress_callback(progress)

        steps_time = time.time() - steps_start
        print(f"✓ ({steps_time:.2f}s)")

        total_time = story_time + tc_time + steps_time

        print(f"\n{'='*80}")
        print(f"✅ 3-Collection Storage Complete! (Total: {total_time:.2f}s)")
        print(f"   Stories: {stats['story_added']} added, {stats['story_updated']} updated")
        print(f"   Test Cases: {stats['test_cases_added']} added, {stats['test_cases_updated']} updated")
        print(f"   Test Steps: {stats['test_steps_added']} added, {stats['test_steps_updated']} updated")
        print(f"{'='*80}\n")

        return stats

    def store_story(self, story_key: str, summary: str, description: str,
                   test_case_count: int, update_existing: bool = False) -> Dict:
        """Store a single story in stories collection"""
        # Check if story exists
        try:
            existing = self.stories.get(ids=[story_key])
            exists = len(existing['ids']) > 0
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

        if "Description:" in description and "Acceptance Criteria:" in description:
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
            "title": summary,  # This is the story title
            "description": story_description if story_description else "",
            "acceptance_criteria": acceptance_criteria if acceptance_criteria else "",
            "test_case_count": str(test_case_count),
            "stored_at": datetime.now().isoformat()
        }

        # Add to collection
        self.stories.add(
            ids=[story_key],
            documents=[document],
            metadatas=[metadata]
        )

        action = 'updated' if exists else 'added'
        return {'action': action, 'story_key': story_key}

    def store_test_case(self, test_key: str, story_key: str, summary: str,
                       step_count: int, update_existing: bool = False) -> Dict:
        """Store a single test case in test_cases collection"""
        # Check if test case exists
        try:
            existing = self.test_cases.get(ids=[test_key])
            exists = len(existing['ids']) > 0
        except:
            exists = False

        if exists and not update_existing:
            return {'action': 'skipped', 'test_key': test_key}

        if exists and update_existing:
            # Delete old version
            self.test_cases.delete(ids=[test_key])

        # Clean text
        summary = self._clean_text(summary)

        # Prepare document (for embedding)
        document = summary

        # Metadata
        metadata = {
            "test_key": test_key,
            "story_key": story_key,
            "summary": summary,
            "step_count": str(step_count),
            "stored_at": datetime.now().isoformat()
        }

        # Add to collection
        self.test_cases.add(
            ids=[test_key],
            documents=[document],
            metadatas=[metadata]
        )

        action = 'updated' if exists else 'added'
        return {'action': action, 'test_key': test_key}

    def store_test_step(self, test_case_key: str, step_number: int,
                       action: str, expected_result: str, update_existing: bool = False) -> Dict:
        """Store a single test step in test_steps collection"""
        step_id = f"{test_case_key}_step_{step_number}"

        # Check if step exists
        try:
            existing = self.test_steps.get(ids=[step_id])
            exists = len(existing['ids']) > 0
        except:
            exists = False

        if exists and not update_existing:
            return {'action': 'skipped', 'step_id': step_id}

        if exists and update_existing:
            # Delete old version
            self.test_steps.delete(ids=[step_id])

        # Clean text
        action = self._clean_text(action)
        expected_result = self._clean_text(expected_result)

        # Prepare document (for embedding)
        document = f"Action: {action}\nExpected Result: {expected_result}"

        # Metadata
        metadata = {
            "test_case_key": test_case_key,
            "step_number": str(step_number),
            "action": action,
            "expected_result": expected_result,
            "stored_at": datetime.now().isoformat()
        }

        # Add to collection
        self.test_steps.add(
            ids=[step_id],
            documents=[document],
            metadatas=[metadata]
        )

        action_result = 'updated' if exists else 'added'
        return {'action': action_result, 'step_id': step_id}

    # ========== RETRIEVAL METHODS ==========

    def get_all_stories(self) -> List[Dict]:
        """Get all stories from stories collection"""
        try:
            results = self.stories.get(include=['documents', 'metadatas'])

            stories = []
            if results and results['ids']:
                for idx, story_id in enumerate(results['ids']):
                    metadata = results['metadatas'][idx] if results['metadatas'] else {}
                    # Clean text when retrieving to fix any encoding issues
                    stories.append({
                        'id': story_id,
                        'story_key': metadata.get('story_key', ''),
                        'title': self._clean_text(metadata.get('title', metadata.get('summary', ''))),
                        'description': self._clean_text(metadata.get('description', '')),
                        'acceptance_criteria': self._clean_text(metadata.get('acceptance_criteria', '')),
                        'test_case_count': metadata.get('test_case_count', '0')
                    })

            return stories
        except Exception as e:
            print(f"Error getting stories: {e}")
            return []

    def get_all_test_cases_new(self) -> List[Dict]:
        """Get all test cases from test_cases collection"""
        try:
            results = self.test_cases.get(include=['documents', 'metadatas'])

            test_cases = []
            if results and results['ids']:
                for idx, tc_id in enumerate(results['ids']):
                    metadata = results['metadatas'][idx] if results['metadatas'] else {}
                    # Clean text when retrieving
                    test_cases.append({
                        'id': tc_id,
                        'test_key': metadata.get('test_key', ''),
                        'story_key': metadata.get('story_key', ''),
                        'summary': self._clean_text(metadata.get('summary', '')),
                        'step_count': metadata.get('step_count', '0')
                    })

            return test_cases
        except Exception as e:
            print(f"Error getting test cases: {e}")
            return []

    def get_all_test_steps_new(self) -> List[Dict]:
        """Get all test steps from test_steps collection"""
        try:
            results = self.test_steps.get(include=['documents', 'metadatas'])

            steps = []
            if results and results['ids']:
                for idx, step_id in enumerate(results['ids']):
                    metadata = results['metadatas'][idx] if results['metadatas'] else {}
                    # Clean text when retrieving
                    steps.append({
                        'id': step_id,
                        'test_case_key': metadata.get('test_case_key', ''),
                        'step_number': int(metadata.get('step_number', '0')),
                        'action': self._clean_text(metadata.get('action', '')),
                        'expected_result': self._clean_text(metadata.get('expected_result', ''))
                    })

            # Sort by test_case_key and step_number
            steps.sort(key=lambda x: (x['test_case_key'], x['step_number']))

            return steps
        except Exception as e:
            print(f"Error getting test steps: {e}")
            return []

    def get_test_cases_by_story(self, story_key: str) -> List[Dict]:
        """Get all test cases for a specific story"""
        results = self.test_cases.get(
            where={"story_key": story_key},
            include=['documents', 'metadatas']
        )

        test_cases = []
        if results and results['ids']:
            for idx, tc_id in enumerate(results['ids']):
                metadata = results['metadatas'][idx] if results['metadatas'] else {}
                test_cases.append({
                    'id': tc_id,
                    'test_key': metadata.get('test_key', ''),
                    'story_key': metadata.get('story_key', ''),
                    'summary': metadata.get('summary', ''),
                    'step_count': metadata.get('step_count', '0')
                })

        return test_cases

    def get_steps_by_test_case(self, test_case_key: str) -> List[Dict]:
        """Get all steps for a specific test case"""
        results = self.test_steps.get(
            where={"test_case_key": test_case_key},
            include=['documents', 'metadatas']
        )

        steps = []
        if results and results['ids']:
            for idx, step_id in enumerate(results['ids']):
                metadata = results['metadatas'][idx] if results['metadatas'] else {}
                steps.append({
                    'id': step_id,
                    'test_case_key': metadata.get('test_case_key', ''),
                    'step_number': int(metadata.get('step_number', '0')),
                    'action': metadata.get('action', ''),
                    'expected_result': metadata.get('expected_result', '')
                })

        # Sort by step_number
        steps.sort(key=lambda x: x['step_number'])

        return steps

    def search_similar_stories(self, query: str, n_results: int = 5) -> List[Dict]:
        """Search for similar stories using vector similarity"""
        results = self.stories.query(
            query_texts=[query],
            n_results=n_results
        )

        matches = []
        if results and results['documents']:
            for idx in range(len(results['documents'][0])):
                metadata = results['metadatas'][0][idx] if results['metadatas'] else {}
                distance = results['distances'][0][idx] if results['distances'] else 0

                matches.append({
                    'story_key': metadata.get('story_key', ''),
                    'summary': metadata.get('summary', ''),
                    'description': metadata.get('description', ''),
                    'test_case_count': metadata.get('test_case_count', '0'),
                    'similarity_score': 1 - distance
                })

        return matches

    # ========== STATISTICS ==========

    def get_statistics(self) -> Dict:
        """Get storage statistics for all 3 collections"""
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

        try:
            test_steps_count = self.test_steps.count()
            if test_steps_count is None:
                test_steps_count = 0
        except:
            test_steps_count = 0

        return {
            'total_stories': stories_count if stories_count is not None else 0,
            'total_test_cases': test_cases_count if test_cases_count is not None else 0,
            'total_test_steps': test_steps_count if test_steps_count is not None else 0,
            'collection_name': 'Multi-Collection (Stories, Test Cases, Steps)'
        }

    def clear_all_collections(self):
        """Clear all 3 collections (Stories, Test Cases, Test Steps)"""
        try:
            # Delete all collections
            self.client.delete_collection(name="stories")
            self.client.delete_collection(name="test_cases")
            self.client.delete_collection(name="test_steps")

            # Recreate collections
            self.stories = self.client.get_or_create_collection(
                name="stories",
                metadata={"description": "JIRA Stories"}
            )

            self.test_cases = self.client.get_or_create_collection(
                name="test_cases",
                metadata={"description": "Test Cases linked to Stories"}
            )

            self.test_steps = self.client.get_or_create_collection(
                name="test_steps",
                metadata={"description": "Individual Test Steps"}
            )

            print("✓ All collections cleared (Stories, Test Cases, Test Steps)")
        except Exception as e:
            print(f"Error clearing collections: {e}")


