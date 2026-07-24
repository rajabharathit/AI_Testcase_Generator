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

        # Decode HTML entities
        text = html.unescape(text)

        # Fix common encoding issues from JIRA
        replacements = {
            'Â': '',  # Remove standalone Â
            'â€¢': '•',  # Bullet point
            'â€"': '—',  # Em dash
            'â€"': '–',  # En dash
            'â€˜': ''',  # Left single quote
            'â€™': ''',  # Right single quote
            'â€œ': '"',  # Left double quote
            'â€': '"',   # Right double quote
            '\u00a0': ' ',  # Non-breaking space
        }

        for old, new in replacements.items():
            text = text.replace(old, new)

        # Remove any remaining invalid UTF-8 sequences
        text = text.encode('utf-8', errors='ignore').decode('utf-8', errors='ignore')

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

        # Keep old collection reference for backward compatibility (will be deprecated)
        self.collection = self.test_cases

    # ========== NEW 3-COLLECTION METHODS ==========

    def store_complete_story_with_tests(self, story_key: str, story_summary: str,
                                        story_description: str, test_cases_list: List[Dict],
                                        update_existing: bool = False) -> Dict:
        """
        Store complete story with test cases and steps in 3 separate collections

        Args:
            story_key: JIRA story key (e.g., 'EAG-3306')
            story_summary: Story summary/title
            story_description: Story description
            test_cases_list: List of test case dictionaries with steps
            update_existing: If True, update existing data

        Returns:
            Dictionary with storage statistics
        """
        import time

        print(f"{'='*80}")
        print(f"📦 Storing Story with Test Cases (3-Collection Architecture)")
        print(f"{'='*80}\n")

        stats = {
            'story_added': 0,
            'test_cases_added': 0,
            'test_steps_added': 0,
            'story_updated': 0,
            'test_cases_updated': 0,
            'test_steps_updated': 0
        }

        # 1. Store Story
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

        # 2. Store Test Cases
        print("📋 Storing Test Cases... ", end='', flush=True)
        tc_start = time.time()
        for test_case in test_cases_list:
            test_key = test_case.get('key', test_case.get('id', ''))
            title = test_case.get('title', '')
            steps = test_case.get('steps', [])

            # Store test case
            tc_result = self.store_test_case(test_key, story_key, title, len(steps), update_existing)
            if tc_result['action'] == 'added':
                stats['test_cases_added'] += 1
            elif tc_result['action'] == 'updated':
                stats['test_cases_updated'] += 1
        tc_time = time.time() - tc_start
        print(f"✓ ({tc_time:.2f}s)")

        # 3. Store Test Steps
        print("📝 Storing Test Steps... ", end='', flush=True)
        steps_start = time.time()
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

    # ========== OLD METHODS (For Backward Compatibility) ==========

    def check_duplicates(self, test_cases: List[Dict], plan_id: int) -> Dict:
        """
        Check for duplicate test cases in ChromaDB

        Returns:
            Dict with 'duplicates', 'new_cases', and 'modified_cases'
        """
        duplicates = []
        new_cases = []
        modified_cases = []

        # Get all existing test case IDs for this plan
        existing_data = self.collection.get(
            where={"plan_id": str(plan_id)},
            include=['documents', 'metadatas']
        )

        # Create a map of existing test cases: tc_id -> document
        existing_map = {}
        if existing_data['ids']:
            for idx, tc_id in enumerate(existing_data['ids']):
                metadata = existing_data['metadatas'][idx]
                doc = existing_data['documents'][idx]
                existing_map[metadata['test_case_id']] = doc

        # Check each test case
        for tc in test_cases:
            # Use 'key' (e.g., EAG-3386) instead of 'id' (numeric)
            tc_id = str(tc.get('key', tc.get('id', '')))

            # Generate document text for comparison
            doc_text = self._generate_document_text(tc, plan_id)

            if tc_id in existing_map:
                # Test case exists - check if content is same
                if existing_map[tc_id] == doc_text:
                    duplicates.append(tc)
                else:
                    modified_cases.append(tc)
            else:
                new_cases.append(tc)

        return {
            'duplicates': duplicates,
            'new_cases': new_cases,
            'modified_cases': modified_cases
        }

    def _generate_document_text(self, tc: Dict, plan_id: int) -> str:
        """Generate document text for a test case"""
        # Use 'key' (e.g., EAG-3386) instead of 'id' (numeric)
        tc_id = str(tc.get('key', tc.get('id', '')))
        title = tc.get('title', '')
        steps = tc.get('steps', [])

        doc_text = f"Test Case ID: {tc_id}\n"
        doc_text += f"Title: {title}\n\n"

        if not steps:
            doc_text += "Step #: N/A\n"
            doc_text += "Action: No steps defined\n"
            doc_text += "Expected Result: \n"
        else:
            for step in steps:
                step_num = step.get('Step')
                action = step.get('Action', '')
                expected = step.get('Expected Result', '')
                doc_text += f"Step #: {step_num}\n"
                doc_text += f"Action: {action}\n"
                doc_text += f"Expected Result: {expected}\n"
                doc_text += "\n"

        return doc_text

    def store_test_cases(self, test_cases: List[Dict], plan_id: int, update_existing: bool = False, story_id: str = None) -> Dict:
        """
        Store test cases in ChromaDB with duplicate checking

        Args:
            test_cases: List of test case dictionaries
            plan_id: Test Execution ID or Plan ID
            update_existing: If True, update existing test cases. If False, skip them.
            story_id: Optional Story ID to link test cases to a story

        Returns:
            Dict with counts of added, updated, and skipped test cases
        """
        print(f"\n{'='*80}")
        print(f"📦 Checking {len(test_cases)} test cases for duplicates...")
        print(f"{'='*80}\n")

        # Check for duplicates
        check_result = self.check_duplicates(test_cases, plan_id)

        duplicates = check_result['duplicates']
        new_cases = check_result['new_cases']
        modified_cases = check_result['modified_cases']

        print(f"✓ New test cases: {len(new_cases)}")
        print(f"✓ Modified test cases: {len(modified_cases)}")
        print(f"✓ Duplicate test cases (no changes): {len(duplicates)}\n")

        documents = []
        metadatas = []
        ids = []
        ids_to_update = []

        # Process new cases
        cases_to_process = new_cases if not update_existing else new_cases + modified_cases

        if update_existing and modified_cases:
            # Delete old versions of modified cases
            for tc in modified_cases:
                # Use 'key' (e.g., EAG-3386) instead of 'id' (numeric)
                tc_id = str(tc.get('key', tc.get('id', '')))
                ids_to_update.append(f"tc_{plan_id}_{tc_id}")

            if ids_to_update:
                print(f"🔄 Updating {len(ids_to_update)} existing test cases...")
                try:
                    self.collection.delete(ids=ids_to_update)
                except Exception as e:
                    print(f"Warning: Could not delete old versions: {e}")

        # Build documents for new/updated cases
        for tc in cases_to_process:
            # Use 'key' (e.g., EAG-3386) instead of 'id' (numeric)
            tc_id = str(tc.get('key', tc.get('id', '')))
            title = tc.get('title', '')
            steps = tc.get('steps', [])

            print(f"Processing TC: {tc_id} - {title[:50]}...")

            # Create document text using helper method
            doc_text = self._generate_document_text(tc, plan_id)
            documents.append(doc_text)

            # Metadata for filtering and retrieval (simplified to match Excel)
            metadata = {
                'test_case_id': tc_id,
                'title': title,
                'plan_id': str(plan_id),
                'step_count': str(len(steps)),
                'timestamp': datetime.now().isoformat()
            }

            # Add story_key if provided
            if story_id:
                metadata['story_key'] = story_id

            metadatas.append(metadata)

            # Use test_case_id as unique ID
            ids.append(f"tc_{plan_id}_{tc_id}")
        
        # Add to ChromaDB collection
        if not documents:
            print("\n⚠️  No new or modified test cases to store!")
            return {
                'added': 0,
                'updated': 0,
                'skipped': len(duplicates),
                'duplicates': duplicates,
                'modified': modified_cases
            }

        print(f"\n📝 Adding {len(documents)} documents to ChromaDB...")

        try:
            self.collection.add(
                documents=documents,
                metadatas=metadatas,
                ids=ids
            )

            added_count = len(new_cases)
            updated_count = len(modified_cases) if update_existing else 0

            print(f"\n{'='*80}")
            print(f"✅ ChromaDB Storage Complete!")
            print(f"   • New test cases added: {added_count}")
            print(f"   • Test cases updated: {updated_count}")
            print(f"   • Duplicates skipped: {len(duplicates)}")
            print(f"{'='*80}\n")

            return {
                'added': added_count,
                'updated': updated_count,
                'skipped': len(duplicates),
                'duplicates': duplicates,
                'modified': modified_cases
            }
        except Exception as e:
            print(f"\n❌ Error storing in ChromaDB: {e}")
            raise
    
    def search_test_cases(self, query: str, n_results: int = 5) -> List[Dict]:
        """
        Search test cases using semantic similarity
        
        Args:
            query: Search query
            n_results: Number of results to return
            
        Returns:
            List of matching test cases
        """
        results = self.collection.query(
            query_texts=[query],
            n_results=n_results
        )
        
        matches = []
        if results and results['documents']:
            for idx, doc in enumerate(results['documents'][0]):
                metadata = results['metadatas'][0][idx] if results['metadatas'] else {}
                distance = results['distances'][0][idx] if results['distances'] else 0
                
                matches.append({
                    'document': doc,
                    'metadata': metadata,
                    'similarity_score': 1 - distance  # Convert distance to similarity
                })
        
        return matches
    
    def get_all_test_cases(self) -> List[Dict]:
        """Get all stored test cases"""
        results = self.collection.get()
        
        test_cases = []
        if results and results['documents']:
            for idx, doc in enumerate(results['documents']):
                metadata = results['metadatas'][idx] if results['metadatas'] else {}
                test_cases.append({
                    'document': doc,
                    'metadata': metadata
                })
        
        return test_cases
    

    
    def store_test_cases_with_story(self, test_cases: List[Dict], test_plan_id: int,
                                    test_suite_id: str, story_key: str, story_title: str,
                                    update_existing: bool = False) -> Dict:
        """
        Store test cases with JIRA story mapping

        Args:
            test_cases: List of test case dictionaries with steps
            test_plan_id: Azure DevOps Test Plan ID
            test_suite_id: Azure DevOps Test Suite ID
            story_key: JIRA story key (e.g., 'EAG-3010')
            story_title: JIRA story title
            update_existing: If True, update existing test cases

        Returns:
            Dictionary with storage statistics
        """
        print(f"\n{'='*80}")
        print(f"📦 Storing Test Cases with Story Mapping")
        print(f"   Story: {story_key} - {story_title}")
        print(f"   Test Plan: {test_plan_id}, Test Suite: {test_suite_id}")
        print(f"   Total test cases: {len(test_cases)}")
        print(f"{'='*80}\n")

        # Check for duplicates
        check_result = self.check_duplicates(test_cases, test_plan_id)
        duplicates = check_result['duplicates']
        new_cases = check_result['new_cases']
        modified_cases = check_result['modified_cases']

        print(f"✓ New test cases: {len(new_cases)}")
        print(f"✓ Modified test cases: {len(modified_cases)}")
        print(f"✓ Duplicates (no changes): {len(duplicates)}")

        # Prepare documents, metadata, and IDs
        documents = []
        metadatas = []
        ids = []

        # Add new test cases
        for tc in new_cases:
            # Use 'key' (e.g., EAG-3386) instead of 'id' (numeric)
            tc_id = str(tc.get('key', tc.get('id', '')))
            title = tc.get('title', 'No title')

            doc_text = self._generate_document_text(tc, test_plan_id)

            documents.append(doc_text)
            metadatas.append({
                "test_case_id": tc_id,
                "title": title,
                "plan_id": str(test_plan_id),
                "suite_id": str(test_suite_id),
                "story_key": story_key,
                "story_title": story_title,
                "step_count": str(len(tc.get('steps', []))),
                "stored_at": datetime.now().isoformat()
            })
            ids.append(f"tc_{tc_id}_{test_plan_id}")

        # Add modified cases if update_existing is True
        if update_existing and modified_cases:
            print(f"\n🔄 Updating {len(modified_cases)} modified test cases...")

            # Delete existing versions
            for tc in modified_cases:
                # Use 'key' (e.g., EAG-3386) instead of 'id' (numeric)
                tc_id = str(tc.get('key', tc.get('id', '')))
                existing_id = f"tc_{tc_id}_{test_plan_id}"
                try:
                    self.collection.delete(ids=[existing_id])
                except:
                    pass  # ID might not exist

            # Add updated versions
            for tc in modified_cases:
                # Use 'key' (e.g., EAG-3386) instead of 'id' (numeric)
                tc_id = str(tc.get('key', tc.get('id', '')))
                title = tc.get('title', 'No title')

                doc_text = self._generate_document_text(tc, test_plan_id)

                documents.append(doc_text)
                metadatas.append({
                    "test_case_id": tc_id,
                    "title": title,
                    "plan_id": str(test_plan_id),
                    "suite_id": str(test_suite_id),
                    "story_key": story_key,
                    "story_title": story_title,
                    "step_count": str(len(tc.get('steps', []))),
                    "stored_at": datetime.now().isoformat(),
                    "updated": "true"
                })
                ids.append(f"tc_{tc_id}_{test_plan_id}")

        # If no new or modified cases, return early
        if not documents:
            print("\nℹ️  No new or modified test cases to store")
            return {
                'added': 0,
                'updated': 0,
                'skipped': len(duplicates),
                'total': 0,
                'story_key': story_key
            }

        print(f"\n📝 Adding {len(documents)} documents to ChromaDB with story mapping...")

        try:
            self.collection.add(
                documents=documents,
                metadatas=metadatas,
                ids=ids
            )

            added_count = len(new_cases)
            updated_count = len(modified_cases) if update_existing else 0

            print(f"\n{'='*80}")
            print(f"✅ ChromaDB Storage Complete!")
            print(f"   • Story: {story_key}")
            print(f"   • New test cases added: {added_count}")
            print(f"   • Test cases updated: {updated_count}")
            print(f"   • Duplicates skipped: {len(duplicates)}")
            print(f"{'='*80}\n")

            return {
                'added': added_count,
                'updated': updated_count,
                'skipped': len(duplicates),
                'total': added_count + updated_count,
                'story_key': story_key
            }
        except Exception as e:
            print(f"\n❌ Error storing in ChromaDB: {e}")
            raise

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

            self.collection = self.test_cases

            print("✓ All collections cleared (Stories, Test Cases, Test Steps)")
        except Exception as e:
            print(f"Error clearing collections: {e}")

    def clear_collection(self):
        """Clear all collections (backward compatibility)"""
        self.clear_all_collections()
