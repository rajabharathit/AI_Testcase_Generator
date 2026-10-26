"""
Epic Bulk Import Workflow
Handles bulk import of epics with all stories and test cases
"""
import time
from datetime import datetime
from typing import Dict, List, Callable, Optional
from jira_service import JiraService
from xray_client import XrayCloudClient
from chroma_storage import ChromaTestCaseStorage


class EpicBulkImportWorkflow:
    """Orchestrates bulk import of epic with stories and test cases"""

    def __init__(self):
        """Initialize services"""
        self.jira_service = JiraService()
        self.xray_client = XrayCloudClient()
        self.chroma_storage = ChromaTestCaseStorage()
    
    def import_epic(self,
                   epic_key: str,
                   progress_callback: Optional[Callable[[int, int, str], None]] = None,
                   status_callback: Optional[Callable[[str], None]] = None,
                   feature_name: Optional[str] = None,
                   project_key: Optional[str] = None) -> Dict:
        """
        Import complete epic with all stories and test cases

        Args:
            epic_key: Epic key (e.g., 'AGRDIG-1000')
            progress_callback: Callback function(current, total, message)
            status_callback: Callback function(status_message)
            feature_name: Optional feature name to tag all imported stories/test cases
                          under. The feature is looked up (or created) under the
                          resolved project.
            project_key: Optional project name/key to tag all imported stories/test
                          cases under. If not provided, it is derived from the epic key.

        Returns:
            Dict with import results
        """
        import_id = f"import_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # Resolve project and feature tagging
        resolved_project_key = (project_key.strip() if project_key and project_key.strip()
                                else (epic_key.split('-')[0] if '-' in epic_key else ''))
        tag_kwargs = {}
        if resolved_project_key:
            tag_kwargs['project_key'] = resolved_project_key
        if feature_name and feature_name.strip():
            feature_id = self.chroma_storage.get_or_create_feature(resolved_project_key, feature_name.strip())
            if feature_id:
                tag_kwargs['feature_id'] = feature_id
                tag_kwargs['feature_name'] = feature_name.strip()
        
        result = {
            'success': False,
            'import_id': import_id,
            'epic_key': epic_key,
            'stories_imported': 0,
            'test_cases_imported': 0,
            'errors': [],
            'started_at': datetime.now().isoformat(),
            'unique_test_keys': set() # Track unique test cases to avoid counting duplicates
        }
        
        try:
            # Create import record
            self._update_status(status_callback, " Fetching epic details...")
            self.chroma_storage.create_import_record(import_id, epic_key)
            
            # Step 1: Get epic details
            epic_summary = self.jira_service.get_epic_summary(epic_key)
            
            if 'error' in epic_summary:
                result['errors'].append(f"Epic not found: {epic_summary['error']}")
                self.chroma_storage.complete_import_record(
                    import_id,
                    status="failed",
                    errors=result['errors']
                )
                return result

            # Step 2: Process stories (SKIP storing epic itself - we only store stories and test cases)
            stories = epic_summary.get('stories', [])
            total_stories = len(stories)
            total_tests = 0

            print(f"\n Epic {epic_key}: Found {total_stories} stories")
            if stories and len(stories) > 0:
                first_story = stories[0]
                print(f" First story sample: {first_story.get('key', 'NO KEY FOUND')}")
                print(f" Story has 'fields': {'fields' in first_story}")
                if 'fields' not in first_story:
                    print(f" Story structure: {list(first_story.keys())}")

            if total_stories == 0:
                error_msg = f"No stories found in epic {epic_key}"
                result['errors'].append(error_msg)
                self.chroma_storage.complete_import_record(
                    import_id,
                    status="completed_with_warnings",
                    errors=result['errors']
                )
                result['success'] = True
                return result

            self._update_status(
                status_callback,
                f" Processing {total_stories} stories..."
            )
            
            for idx, story in enumerate(stories):
                try:
                    # Safely get story key
                    story_key = story.get('key', f'Unknown-{idx}')

                    # Update progress
                    self._update_progress(
                        progress_callback,
                        idx + 1,
                        total_stories,
                        f"Processing {story_key}..."
                    )

                    # Process single story (returns set of unique test keys)
                    test_keys_added = self._process_story(
                        story,
                        epic_key,
                        status_callback,
                        result['unique_test_keys'],
                        tag_kwargs
                    )

                    result['stories_imported'] += 1
                    # Count only unique test cases
                    result['test_cases_imported'] = len(result['unique_test_keys'])

                    # Update import progress
                    self.chroma_storage.update_import_progress(
                        import_id,
                        stories_count=result['stories_imported'],
                        tests_count=result['test_cases_imported']
                    )

                except Exception as e:
                    error_msg = f"Error processing story {idx+1}: {str(e)}"
                    result['errors'].append(error_msg)
                    print(f" {error_msg}")
                    import traceback
                    traceback.print_exc()
            
            # Step 4: Skip updating epic counts (we don't store epics anymore)

            # Update feature counts if stories/test cases were tagged to a feature
            if tag_kwargs.get('feature_id'):
                self.chroma_storage.update_feature_counts(tag_kwargs['feature_id'])

            # Complete import record
            self.chroma_storage.complete_import_record(
                import_id,
                stories=result['stories_imported'],
                tests=result['test_cases_imported'],
                status="completed" if not result['errors'] else "completed_with_errors",
                errors=result['errors']
            )
            
            result['success'] = True
            result['completed_at'] = datetime.now().isoformat()

            # Calculate duration in seconds
            from datetime import datetime as dt
            start_time = dt.fromisoformat(result['started_at'])
            end_time = dt.fromisoformat(result['completed_at'])
            duration = (end_time - start_time).total_seconds()
            result['duration_seconds'] = int(duration)

            # Remove the unique_test_keys set from result (not JSON serializable)
            result.pop('unique_test_keys', None)

            self._update_status(
                status_callback,
                f" Import complete! {result['stories_imported']} stories, {result['test_cases_imported']} tests"
            )

            return result
            
        except Exception as e:
            result['errors'].append(f"Import failed: {str(e)}")
            self.chroma_storage.complete_import_record(
                import_id,
                status="failed",
                errors=result['errors']
            )
            return result

    def _process_story(self, story: Dict, epic_key: str,
                      status_callback: Optional[Callable[[str], None]] = None,
                      unique_test_keys: set = None,
                      tag_kwargs: Optional[Dict] = None) -> set:
        """
        Process a single story: store story and fetch/store test cases

        Args:
            story: Story data from Jira
            epic_key: Epic key
            status_callback: Status callback function
            unique_test_keys: Set of unique test keys to track duplicates
            tag_kwargs: Optional dict with project_key/feature_id/feature_name to
                        tag the story and its test cases with

        Returns:
            Set of test case keys added (for deduplication)
        """
        if unique_test_keys is None:
            unique_test_keys = set()
        if tag_kwargs is None:
            tag_kwargs = {}
        from app import parse_adf_to_text

        # Safely extract story key
        if 'key' not in story:
            raise ValueError(f"Story data missing 'key' field: {story}")

        story_key = story['key']
        fields = story.get('fields', {})

        if not fields:
            raise ValueError(f"Story {story_key} has no 'fields' data")

        # Extract story details
        summary = fields.get('summary', '')

        # Extract description
        description = fields.get('description', '')
        if isinstance(description, dict):
            description = parse_adf_to_text(description)

        # Extract acceptance criteria
        acceptance_criteria = self._extract_acceptance_criteria(fields)

        # Combine description and AC
        full_description = f"Description:\n{description}\n\nAcceptance Criteria:\n{acceptance_criteria}"

        # Store story in ChromaDB
        self.chroma_storage.store_story_with_epic(
            epic_key=epic_key,
            story_key=story_key,
            summary=summary,
            description=full_description,
            test_case_count=0, # Will update later
            update_existing=True,
            status=(fields.get('status') or {}).get('name', ''),
            priority=(fields.get('priority') or {}).get('name', ''),
            assignee=(fields.get('assignee') or {}).get('displayName', ''),
            source='jira',
            **tag_kwargs
        )

        # Try to fetch test cases from Xray using multiple methods
        test_count = 0
        try:
            self.xray_client.authenticate()

            # Method 1: Get tests directly linked to the story (primary method)
            test_keys_from_story = self.xray_client.get_tests_for_story(story_key)

            for test_key in test_keys_from_story:
                try:
                    test_details = self.xray_client.get_test_details_with_steps(test_key)

                    # Store test case
                    self.chroma_storage.store_test_case_with_epic(
                        epic_key=epic_key,
                        source='xray',
                        test_case_key=test_details['key'],
                        story_key=story_key,
                        title=test_details['title'],
                        steps=test_details['steps'],
                        test_execution_id='', # No specific execution
                        status='TODO',
                        **tag_kwargs
                    )
                    # Track unique test keys
                    unique_test_keys.add(test_details['key'])
                    test_count += 1
                except Exception as e:
                    print(f"Warning: Could not fetch test {test_key}: {e}")

            # Method 2: Also check Test Execution subtasks (fallback)
            if test_count == 0:
                subtasks = fields.get('subtasks', [])
                test_executions = []

                for subtask in subtasks:
                    subtask_type = subtask.get('fields', {}).get('issuetype', {}).get('name', '')
                    if 'Test' in subtask_type or 'Sub Test Execution' in subtask_type:
                        test_exec_key = subtask.get('key')
                        test_executions.append(test_exec_key)

                        # Fetch test cases from this test execution
                        try:
                            test_keys = self.xray_client.get_tests_from_test_execution(test_exec_key)

                            for test_key in test_keys:
                                test_details = self.xray_client.get_test_details_with_steps(test_key)

                                # Store test case
                                self.chroma_storage.store_test_case_with_epic(
                                    epic_key=epic_key,
                                    source='xray',
                                    test_case_key=test_details['key'],
                                    story_key=story_key,
                                    title=test_details['title'],
                                    steps=test_details['steps'],
                                    test_execution_id=test_exec_key,
                                    status='TODO',
                                    **tag_kwargs
                                )
                                # Track unique test keys
                                unique_test_keys.add(test_details['key'])
                                test_count += 1
                        except Exception as e:
                            print(f"Warning: Could not fetch tests from execution {test_exec_key}: {e}")

            # Update story test count in ChromaDB
            if test_count > 0:
                self.chroma_storage.store_story(
                    story_key=story_key,
                    summary=summary,
                    description=full_description,
                    test_case_count=test_count,
                    update_existing=True,
                    epic_key=epic_key,
                    **tag_kwargs
                )

            print(f" Story {story_key}: {test_count} test cases imported")

        except Exception as e:
            print(f"Warning: Could not fetch Xray test cases for {story_key}: {e}")

        return unique_test_keys

    def _extract_acceptance_criteria(self, fields: Dict) -> str:
        """Extract acceptance criteria from Jira fields"""
        from app import parse_adf_to_text

        # Known AC field IDs from different Jira instances
        known_ac_fields = [
            'customfield_10091', # Common AC field
            'customfield_10092',
            'customfield_10093',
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
                            print(f" Found AC in field: {field_id}")
                            return parsed
                    elif isinstance(value, str) and len(value.strip()) > 5:
                        print(f" Found AC in field: {field_id} (string)")
                        return value

        # Method 2: Search for any custom field with "criteria" or "acceptance" in the name
        # First, we need to check all custom fields with ADF content
        skip_fields = ["attachment", "customfield_10223", "description", "customfield_10014"] # Skip epic link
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
                        # Look for bullet lists OR task lists (checkboxes) OR any structured content
                        has_list = any(node.get('type') in ['bulletList', 'taskList', 'orderedList']
                                     for node in content)

                        # Higher priority for fields with lists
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
            # Sort by priority first, then length
            potential_ac_fields.sort(key=lambda x: (x['priority'], x['length']), reverse=True)
            print(f" Found AC in field: {potential_ac_fields[0]['field_name']} (auto-detected)")
            return potential_ac_fields[0]['parsed']

        return ""

    def _update_progress(self, callback, current: int, total: int, message: str):
        """Update progress if callback is provided"""
        if callback:
            callback(current, total, message)

    def _update_status(self, callback, message: str):
        """Update status if callback is provided"""
        if callback:
            callback(message)
        else:
            print(message)
