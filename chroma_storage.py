"""
ChromaDB Storage for Test Cases
Stores Azure DevOps test cases for AI-based retrieval and analysis
"""
import chromadb
from chromadb.config import Settings
from typing import List, Dict
import json
from datetime import datetime


class ChromaTestCaseStorage:
    """Storage manager for test cases in ChromaDB"""
    
    def __init__(self, persist_directory: str = "./chroma_db"):
        """Initialize ChromaDB client"""
        try:
            self.client = chromadb.PersistentClient(path=persist_directory)
        except:
            # Fallback to old method if PersistentClient not available
            self.client = chromadb.Client(Settings(
                chroma_db_impl="duckdb+parquet",
                persist_directory=persist_directory,
                anonymized_telemetry=False
            ))

        # Create or get collection for test cases
        self.collection = self.client.get_or_create_collection(
            name="test_cases",
            metadata={"description": "Azure DevOps Test Cases"}
        )
    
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
    
    def get_statistics(self) -> Dict:
        """Get storage statistics"""
        count = self.collection.count()
        
        return {
            'total_test_cases': count,
            'collection_name': self.collection.name
        }
    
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

    def clear_collection(self):
        """Clear all test cases from collection"""
        try:
            self.client.delete_collection(name="test_cases")
            self.collection = self.client.get_or_create_collection(
                name="test_cases",
                metadata={"description": "Azure DevOps Test Cases"}
            )
            print("✓ Collection cleared")
        except Exception as e:
            print(f"Error clearing collection: {e}")
