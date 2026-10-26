"""
Story Import Workflow
Import story details and test cases from Jira/Xray to ChromaDB
"""
from typing import Dict, Optional, Any
from jira_service import JiraService
from xray_client import XrayCloudClient
from chroma_storage import ChromaTestCaseStorage
import re


def parse_adf_to_text(adf_content: Dict[str, Any]) -> str:
    """
    Parse Atlassian Document Format (ADF) to readable text
    (Copied from app.py to avoid circular import)
    """
    if not adf_content:
        return ""

    if not isinstance(adf_content, dict):
        return str(adf_content)

    if adf_content.get("type")!= "doc" and "content" not in adf_content:
        if "text" in adf_content:
            return str(adf_content.get("text"))
        return str(adf_content)

    def parse_node(node: Dict[str, Any], level: int = 0) -> str:
        """Recursively parse ADF nodes"""
        if not node or not isinstance(node, dict):
            return ""

        node_type = node.get("type", "")
        content = node.get("content", [])
        text = node.get("text", "")

        result = ""

        if node_type == "doc":
            for child in content:
                result += parse_node(child, level)
        elif node_type == "paragraph":
            for child in content:
                result += parse_node(child, level)
            result += "\n\n"
        elif node_type == "text":
            result += text
        elif node_type == "bulletList":
            for child in content:
                result += parse_node(child, level)
        elif node_type == "listItem":
            for child in content:
                item_text = parse_node(child, level + 1)
                result += f" • {item_text.strip()}\n"
        elif node_type == "orderedList":
            for idx, child in enumerate(content, 1):
                item_text = parse_node(child, level + 1)
                result += f" {idx}. {item_text.strip()}\n"
        elif node_type == "taskList":
            for child in content:
                result += parse_node(child, level)
        elif node_type == "taskItem":
            checked = node.get("attrs", {}).get("state") == "DONE"
            checkbox = "[x]" if checked else "[ ]"
            task_text = ""
            for child in content:
                task_text += parse_node(child, level)
            result += f"{checkbox} {task_text.strip()}\n"
        else:
            if content:
                for child in content:
                    result += parse_node(child, level)

        return result

    try:
        return parse_node(adf_content).strip()
    except Exception as e:
        return str(adf_content)


class StoryImportWorkflow:
    """Import story and test cases from Jira/Xray to ChromaDB"""
    
    def __init__(self):
        """Initialize services"""
        self.jira_service = JiraService()
        self.xray_client = XrayCloudClient()
        self.chroma_storage = ChromaTestCaseStorage()
    
    def import_story_with_tests(self, story_key: str, feature_name: Optional[str] = None,
                                project_key: Optional[str] = None) -> Dict:
        """
        Import story details and test cases from Jira/Xray to ChromaDB

        Args:
            story_key: Story ID (e.g., 'AGRDIG-3059')
            feature_name: Optional feature name to tag the story/test cases under.
                          If provided, the feature is looked up (or created) under
                          the resolved project.
            project_key: Optional project name/key to tag the story/test cases under.
                          If not provided, it is derived from the story key prefix.

        Returns:
            Import results
        """
        result = {
            'success': False,
            'story_key': story_key,
            'story_stored': False,
            'test_cases_stored': 0,
            'test_executions_found': 0,
            'errors': []
        }

        # Resolve project and feature tagging
        resolved_project_key = (project_key.strip() if project_key and project_key.strip()
                                else (story_key.split('-')[0] if '-' in story_key else ''))
        tag_kwargs = {}
        if resolved_project_key:
            tag_kwargs['project_key'] = resolved_project_key
        if feature_name and feature_name.strip():
            feature_id = self.chroma_storage.get_or_create_feature(resolved_project_key, feature_name.strip())
            if feature_id:
                tag_kwargs['feature_id'] = feature_id
                tag_kwargs['feature_name'] = feature_name.strip()

        try:
            # Step 1: Fetch story from Jira
            story_data = self.jira_service.get_issue(story_key)
            
            if not story_data or 'fields' not in story_data:
                result['errors'].append(f"Story {story_key} not found in Jira")
                return result
            
            fields = story_data['fields']
            
            # Extract story details
            summary = fields.get('summary', '')
            description_adf = fields.get('description', {})
            description = parse_adf_to_text(description_adf) if description_adf else ''

            # Extract acceptance criteria using the same logic as epic import
            acceptance_criteria = self._extract_acceptance_criteria(fields)

            # Debug logging
            print(f"\n Story Import: {story_key}", flush=True)
            print(f" Summary: {summary[:50]}...", flush=True)
            print(f" Description length: {len(description)}", flush=True)
            print(f" Acceptance Criteria length: {len(acceptance_criteria)}", flush=True)
            if acceptance_criteria:
                print(f" AC Preview: {acceptance_criteria[:100]}...", flush=True)
            else:
                print(f" No Acceptance Criteria found!", flush=True)

            # Extract epic key if exists
            epic_key = None
            if fields.get('parent'):
                epic_key = fields['parent'].get('key')
            
            # Extract additional metadata
            status = (fields.get('status') or {}).get('name', 'Unknown')
            priority = (fields.get('priority') or {}).get('name', 'Medium')
            assignee = (fields.get('assignee') or {}).get('displayName', 'Unassigned')
            
            # Step 2: Fetch test cases from Xray using multiple methods
            test_cases = []
            test_executions = []

            try:
                self.xray_client.authenticate()

                # Method 1: Get tests directly linked to the story (primary method)
                test_keys_from_story = self.xray_client.get_tests_for_story(story_key)

                for test_key in test_keys_from_story:
                    try:
                        test_details = self.xray_client.get_test_details_with_steps(test_key)
                        test_cases.append({
                            'key': test_details['key'],
                            'title': test_details['title'],
                            'steps': test_details['steps'],
                            'test_execution_key': '' # No specific execution
                        })
                    except Exception as e:
                        result['errors'].append(f"Failed to fetch test {test_key}: {str(e)}")

                # Method 2: Also check test executions from subtasks (fallback)
                if len(test_cases) == 0:
                    subtasks = fields.get('subtasks', [])
                    for subtask in subtasks:
                        subtask_type = subtask.get('fields', {}).get('issuetype', {}).get('name', '')
                        if 'Test' in subtask_type:
                            test_exec_key = subtask.get('key')
                            test_executions.append(test_exec_key)

                            # Fetch test cases from this test execution
                            try:
                                test_keys = self.xray_client.get_tests_from_test_execution(test_exec_key)

                                for test_key in test_keys:
                                    test_details = self.xray_client.get_test_details_with_steps(test_key)
                                    test_cases.append({
                                        'key': test_details['key'],
                                        'title': test_details['title'],
                                        'steps': test_details['steps'],
                                        'test_execution_key': test_exec_key
                                    })
                            except Exception as e:
                                result['errors'].append(f"Failed to fetch tests from {test_exec_key}: {str(e)}")

            except Exception as e:
                result['errors'].append(f"Failed to fetch test cases: {str(e)}")
            
            result['test_executions_found'] = len(test_executions)
            
            # Step 3: Store story in ChromaDB
            try:
                if epic_key:
                    story_stored = self.chroma_storage.store_story_with_epic(
                        epic_key=epic_key,
                        story_key=story_key,
                        summary=summary,
                        description=description,
                        acceptance_criteria=acceptance_criteria,
                        test_case_count=len(test_cases),
                        status=status,
                        priority=priority,
                        assignee=assignee,
                        **tag_kwargs
                    )
                else:
                    story_stored = self.chroma_storage.store_story(
                        story_key=story_key,
                        summary=summary,
                        description=description,
                        acceptance_criteria=acceptance_criteria,
                        test_case_count=len(test_cases),
                        status=status,
                        priority=priority,
                        assignee=assignee,
                        update_existing=True,
                        **tag_kwargs
                    )

                result['story_stored'] = story_stored
            except Exception as e:
                result['errors'].append(f"Failed to store story: {str(e)}")

            # Step 4: Store test cases in ChromaDB
            for test_case in test_cases:
                try:
                    if epic_key:
                        self.chroma_storage.store_test_case_with_epic(
                            epic_key=epic_key,
                            source='xray',
                            test_case_key=test_case['key'],
                            story_key=story_key,
                            title=test_case['title'],
                            steps=test_case['steps'],
                            test_execution_id=test_case['test_execution_key'],
                            status='TODO',
                            **tag_kwargs
                        )
                    else:
                        # Store without epic
                        self.chroma_storage.store_test_case_with_steps(
                            test_key=test_case['key'],
                            story_key=story_key,
                            summary=test_case['title'],
                            steps=test_case['steps'],
                            update_existing=True,
                            title=test_case['title'],
                            **tag_kwargs
                        )

                    result['test_cases_stored'] += 1
                except Exception as e:
                    result['errors'].append(f"Failed to store test {test_case['key']}: {str(e)}")

            if tag_kwargs.get('feature_id'):
                self.chroma_storage.update_feature_counts(tag_kwargs['feature_id'])

            result['success'] = result['story_stored']
            return result

        except Exception as e:
            result['errors'].append(f"Import failed: {str(e)}")
            return result

    def _extract_acceptance_criteria(self, fields: dict) -> str:
        """Extract acceptance criteria from Jira fields"""
        # Known AC field IDs from different Jira instances
        known_ac_fields = [
            'customfield_10091', # Common AC field
            'customfield_10092',
            'customfield_10093',
            'customfield_10050',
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
                            print(f" Found AC in field: {field_id} (ADF, {len(parsed)} chars)", flush=True)
                            return parsed
                    elif isinstance(value, str) and len(value.strip()) > 5:
                        print(f" Found AC in field: {field_id} (string, {len(value)} chars)", flush=True)
                        return value

        # Method 2: Search for any custom field with ADF content
        skip_fields = ["attachment", "customfield_10223", "description", "customfield_10014"]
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
                        has_list = any(node.get('type') in ['bulletList', 'taskList', 'orderedList']
                                     for node in content)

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
            potential_ac_fields.sort(key=lambda x: (x['priority'], x['length']), reverse=True)
            return potential_ac_fields[0]['parsed']

        return ""
