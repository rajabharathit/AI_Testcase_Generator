"""
Xray Cloud API Client
Fetches test cases from Xray (JIRA Test Management)
Documentation: https://docs.getxray.app/display/XRAYCLOUD/Authentication+-+REST+v2
"""
import requests
from typing import Dict, List
from config import Config
import re
import html
import time

# ANSI color codes for console output
class Colors:
    GREEN = '\033[92m'
    CYAN = '\033[96m'
    YELLOW = '\033[93m'
    RESET = '\033[0m'


class XrayCloudClient:
    """Client for Xray Cloud API - Test Management for JIRA"""
    
    def __init__(self, client_id: str = None, client_secret: str = None):
        """Initialize Xray Cloud API client"""
        self.client_id = client_id or Config.XRAY_CLIENT_ID
        self.client_secret = client_secret or Config.XRAY_CLIENT_SECRET
        self.base_url = "https://xray.cloud.getxray.app/api/v2"
        self.graphql_url = "https://xray.cloud.getxray.app/api/v2/graphql"
        self.token = None
    
    def authenticate(self) -> str:
        """
        Authenticate with Xray Cloud API and get bearer token
        
        Returns:
            Bearer token
        """
        if not self.client_id or not self.client_secret:
            raise Exception("Xray Client ID and Client Secret are required")
        
        auth_url = f"{self.base_url}/authenticate"
        payload = {
            "client_id": self.client_id,
            "client_secret": self.client_secret
        }
        
        try:
            response = requests.post(auth_url, json=payload, timeout=30)
            response.raise_for_status()
            self.token = response.text.strip('"')  # Remove quotes from token
            print(f"{Colors.GREEN}Authenticated with Xray Cloud API{Colors.RESET}\n")
            return self.token
        except requests.exceptions.RequestException as e:
            raise Exception(f"Xray authentication failed: {str(e)}")
    
    def get_tests_from_test_execution(self, test_execution_key: str) -> List[str]:
        """
        Get all test keys from a Test Execution (Sub-Test Execution like EAG-3394)

        Args:
            test_execution_key: Test Execution key (e.g., EAG-3394)

        Returns:
            List of test case keys
        """
        start_time = time.time()

        if not self.token:
            self.authenticate()

        # GraphQL query with proper JQL escaping
        query = """
        query($jql: String!) {
            getTestExecutions(jql: $jql, limit: 1) {
                total
                results {
                    issueId
                    jira(fields: ["key"])
                    testRuns(limit: 100) {
                        total
                        results {
                            test {
                                issueId
                                jira(fields: ["key", "summary"])
                            }
                        }
                    }
                }
            }
        }
        """

        variables = {
            "jql": f"key = {test_execution_key}"
        }

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }

        try:
            response = requests.post(
                self.graphql_url,
                json={"query": query, "variables": variables},
                headers=headers,
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            # Check for GraphQL errors
            if 'errors' in data:
                error_msg = data['errors'][0].get('message', 'Unknown GraphQL error')
                raise Exception(f"GraphQL error: {error_msg}")

            # Extract test keys from response
            test_keys = []
            results = data.get('data', {}).get('getTestExecutions', {}).get('results', [])

            if results:
                test_runs = results[0].get('testRuns', {}).get('results', [])
                for test_run in test_runs:
                    test_key = test_run.get('test', {}).get('jira', {}).get('key')
                    if test_key:
                        test_keys.append(test_key)

            elapsed_time = time.time() - start_time
            print(f"Fetching {len(test_keys)} tests in Sub Test Execution: {Colors.CYAN}{elapsed_time:.2f}s{Colors.RESET}\n")
            return test_keys

        except requests.exceptions.RequestException as e:
            raise Exception(f"Failed to get tests from Test Execution: {str(e)}")
    
    def get_tests_for_story(self, story_key: str) -> List[str]:
        """
        Get all test keys that are linked to a story

        Args:
            story_key: Story key (e.g., 'AGRDIG-3059')

        Returns:
            List of test case keys
        """
        # NOTE: The Xray Cloud JQL function "requirementTests('<key>')" is
        # documented but fails with "Get approximate count for JQL failed!"
        # on this Jira/Xray instance (confirmed via direct GraphQL calls --
        # plain JQL like "project = X" or "issuetype = 'Test'" works fine,
        # but any jql using requirementTests()/testIssues() errors out).
        # Instead, resolve linked Test issues directly via the Jira REST API
        # issuelinks field on the story, which is reliable across instances.
        try:
            from jira_service import JiraService
            jira_service = JiraService()

            issue = jira_service.get_issue(story_key, fields=['issuelinks'])
            issue_links = issue.get('fields', {}).get('issuelinks', [])

            test_keys = []
            for link in issue_links:
                linked_issue = link.get('inwardIssue') or link.get('outwardIssue')
                if not linked_issue:
                    continue

                issue_type = linked_issue.get('fields', {}).get('issuetype', {}).get('name', '')
                linked_key = linked_issue.get('key')

                if issue_type == 'Test' and linked_key:
                    test_keys.append(linked_key)

            print(f"Found {len(test_keys)} tests linked to story {story_key}")
            return test_keys

        except Exception as e:
            print(f"Warning: Could not fetch tests for story {story_key}: {str(e)}")
            return []

    def get_test_details_with_steps(self, test_key: str) -> Dict:
        """
        Get full test case details including steps using GraphQL

        Args:
            test_key: Test case key (e.g., EAG-3381)

        Returns:
            Test case details with steps
        """
        start_time = time.time()

        if not self.token:
            self.authenticate()

        # GraphQL query with proper JQL escaping
        query = """
        query($jql: String!) {
            getTests(jql: $jql, limit: 1) {
                total
                results {
                    issueId
                    jira(fields: ["key", "summary", "description"])
                    testType {
                        name
                        kind
                    }
                    steps {
                        action
                        data
                        result
                    }
                }
            }
        }
        """

        variables = {
            "jql": f"key = {test_key}"
        }

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }

        try:
            response = requests.post(
                self.graphql_url,
                json={"query": query, "variables": variables},
                headers=headers,
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            # Check for GraphQL errors
            if 'errors' in data:
                error_msg = data['errors'][0].get('message', 'Unknown GraphQL error')
                raise Exception(f"GraphQL error: {error_msg}")

            # Extract test details
            results = data.get('data', {}).get('getTests', {}).get('results', [])

            if not results:
                raise Exception(f"Test {test_key} not found")

            test_data = results[0]
            jira_data = test_data.get('jira', {})

            # Parse test steps
            steps_raw = test_data.get('steps', [])
            steps = []

            for idx, step in enumerate(steps_raw, start=1):
                action = self._clean_html(step.get('action', ''))
                data_value = self._clean_html(step.get('data', ''))
                expected = self._clean_html(step.get('result', ''))

                steps.append({
                    'Step': idx,
                    'Action': action,
                    'Data': data_value,
                    'Expected Result': expected
                })

            result = {
                'id': test_data.get('issueId'),
                'key': jira_data.get('key'),
                'title': jira_data.get('summary'),
                'description': jira_data.get('description', ''),
                'test_type': test_data.get('testType', {}).get('name', 'Manual'),
                'steps': steps,
                'step_count': len(steps)
            }

            elapsed_time = time.time() - start_time
            print(f"Test Case {test_key} Fetching: {Colors.CYAN}{elapsed_time:.2f}s{Colors.RESET}")
            return result

        except requests.exceptions.RequestException as e:
            raise Exception(f"Failed to get test details for {test_key}: {str(e)}")

    def _clean_html(self, html_text: str) -> str:
        """
        Clean HTML tags and decode entities from text

        Args:
            html_text: Text with HTML tags

        Returns:
            Clean text
        """
        if not html_text:
            return ''

        # Decode HTML entities
        text = html.unescape(html.unescape(html_text))

        # Remove HTML tags
        text = re.sub(r'<[^>]+>', '', text)

        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text).strip()

        return text

    def export_to_excel(self, test_cases: List[Dict], output_file: str = None, story_id: str = None) -> str:
        """
        Export test cases with steps to Excel

        Args:
            test_cases: List of test case dictionaries
            output_file: Output file path (optional)
            story_id: JIRA story ID (optional)

        Returns:
            Path to Excel file
        """
        import pandas as pd
        from datetime import datetime

        if not output_file:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = f"xray_test_cases_{timestamp}.xlsx"

        rows = []

        for tc_idx, tc in enumerate(test_cases, start=1):
            tc_id = tc.get('key')
            title = tc.get('title')
            steps = tc.get('steps', [])

            if not steps:
                rows.append({
                    'RecID': tc_idx,
                    'Story ID': story_id if story_id else '',
                    'Test Case ID': tc_id,
                    'Title': title,
                    'Step #': 'N/A',
                    'Action': 'No steps defined',
                    'Data': '',
                    'Expected Result': ''
                })
            else:
                for step_idx, step in enumerate(steps):
                    is_first_step = (step_idx == 0)
                    rows.append({
                        'RecID': tc_idx if is_first_step else '',
                        'Story ID': story_id if (story_id and is_first_step) else '',
                        'Test Case ID': tc_id if is_first_step else '',
                        'Title': title if is_first_step else '',
                        'Step #': step.get('Step'),
                        'Action': step.get('Action'),
                        'Data': step.get('Data', ''),
                        'Expected Result': step.get('Expected Result', '')
                    })

            # Add blank row between test cases
            if tc_idx < len(test_cases):
                rows.append({k: '' for k in ['RecID', 'Story ID', 'Test Case ID', 'Title', 'Step #', 'Action', 'Data', 'Expected Result']})

        df = pd.DataFrame(rows)

        with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Test Cases', index=False)

            worksheet = writer.sheets['Test Cases']
            for idx, col in enumerate(df.columns):
                max_length = max(df[col].astype(str).apply(len).max(), len(col)) + 2
                worksheet.column_dimensions[chr(65 + idx)].width = min(max_length, 80)

        print(f"\n=================================\n")
        print(f"{Colors.GREEN}Excel file created: {output_file}{Colors.RESET}\n")
        return output_file

    # ========== CREATE OPERATIONS (NEW) ==========

    def create_test_in_jira(self, project_key: str, summary: str,
                           steps: List[Dict], story_key: str = None,
                           description: str = "") -> Dict:
        """
        Create a Test issue in Jira with Xray test steps

        Args:
            project_key: Jira project key (e.g., 'AGRDIG')
            summary: Test case title
            steps: List of test steps [{'Action': '...', 'Data': '...', 'Expected Result': '...'}]
            story_key: Story to link test to (optional)
            description: Test description (optional)

        Returns:
            Created test issue data with key
        """
        if not self.token:
            self.authenticate()

        from jira_service import JiraService
        jira_service = JiraService()

        # Step 1: Create Test issue in Jira
        print(f"Creating Test issue in Jira: {summary}")

        test_issue = jira_service.create_test_issue(
            project_key=project_key,
            summary=summary,
            description=description,
            story_key=story_key
        )

        test_key = test_issue['key']
        test_issue_id = test_issue['id']
        print(f"{Colors.GREEN}Test issue created: {test_key}{Colors.RESET}")

        # Step 2: Add test steps to Xray
        print(f"Adding test steps to Xray...")
        steps_ok = self.add_test_steps(test_key, steps, issue_id=test_issue_id)
        if not steps_ok:
            raise Exception(f"Test issue {test_key} was created but one or more steps failed to save in Xray")
        print(f"{Colors.GREEN}Test steps added to {test_key}{Colors.RESET}")

        return {
            'key': test_key,
            'id': test_issue_id,
            'summary': summary,
            'steps_count': len(steps)
        }

    def add_test_steps(self, test_key: str, steps: List[Dict], issue_id: str = None) -> bool:
        """
        Add/update test steps to an existing Manual test in Xray Cloud.

        Xray Cloud does not expose a REST endpoint for managing test steps
        (that only exists for Xray Server/Data Center) - steps must be added
        one at a time via the Xray Cloud GraphQL API's addTestStep mutation,
        which requires the Jira issue's internal numeric id (not its key).

        Args:
            test_key: Test issue key (e.g., 'AGRDIG-6000'), used to resolve
                      the issue id if issue_id is not already known.
            steps: List of test steps [{'Action': '...', 'Data': '...', 'Expected Result': '...'}]
            issue_id: Jira internal issue id for the test, if already known
                      (avoids an extra lookup call).

        Returns:
            True if all steps were added successfully, False if any failed.
        """
        if not self.token:
            self.authenticate()

        if issue_id is None:
            from jira_service import JiraService
            jira_service = JiraService()
            issue = jira_service.get_issue(test_key, fields=['summary'])
            issue_id = issue.get('id')
            if not issue_id:
                print(f"Error adding steps to {test_key}: could not resolve issue id")
                return False

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }

        mutation = """
        mutation AddTestStep($issueId: String!, $step: CreateStepInput!) {
            addTestStep(issueId: $issueId, step: $step) {
                id
            }
        }
        """

        all_ok = True
        for step in steps:
            variables = {
                "issueId": str(issue_id),
                "step": {
                    "action": step.get('Action', '') or '',
                    "data": step.get('Data', '') or '',
                    "result": step.get('Expected Result', '') or ''
                }
            }
            try:
                response = requests.post(
                    self.graphql_url,
                    json={"query": mutation, "variables": variables},
                    headers=headers,
                    timeout=30
                )
                if not response.ok:
                    print(f"Error adding step to {test_key}: {response.status_code} {response.text}")
                    all_ok = False
                    continue
                data = response.json()
                if 'errors' in data:
                    error_msg = data['errors'][0].get('message', 'Unknown GraphQL error')
                    print(f"Error adding step to {test_key}: {error_msg}")
                    all_ok = False
            except requests.exceptions.RequestException as e:
                print(f"Error adding step to {test_key}: {str(e)}")
                all_ok = False

        return all_ok

    def remove_all_test_steps(self, issue_id: str) -> bool:
        """
        Remove all existing steps from a Manual test in Xray Cloud, so new
        steps can be added fresh (used when overriding an existing test).

        Args:
            issue_id: Jira internal issue id for the test

        Returns:
            True if successful
        """
        if not self.token:
            self.authenticate()

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }

        mutation = """
        mutation RemoveAllTestSteps($issueId: String!) {
            removeAllTestSteps(issueId: $issueId)
        }
        """
        variables = {"issueId": str(issue_id)}

        try:
            response = requests.post(
                self.graphql_url,
                json={"query": mutation, "variables": variables},
                headers=headers,
                timeout=30
            )
            if not response.ok:
                print(f"Error removing steps for issue {issue_id}: {response.status_code} {response.text}")
                return False
            data = response.json()
            if 'errors' in data:
                error_msg = data['errors'][0].get('message', 'Unknown GraphQL error')
                print(f"Error removing steps for issue {issue_id}: {error_msg}")
                return False
            return True
        except requests.exceptions.RequestException as e:
            print(f"Error removing steps for issue {issue_id}: {str(e)}")
            return False

    def update_test_in_jira(self, test_key: str, test_issue_id: str,
                           summary: str, steps: List[Dict]) -> Dict:
        """
        Update an existing Test issue's title and steps (used by the
        "Override" push option: overwrites a currently-linked test instead
        of creating a new one).

        Args:
            test_key: Existing Test issue key (e.g., 'AGRDIG-6000')
            test_issue_id: Jira internal issue id for the test
            summary: New test case title
            steps: New list of test steps

        Returns:
            Updated test data with key
        """
        if not self.token:
            self.authenticate()

        from jira_service import JiraService
        jira_service = JiraService()

        print(f"Updating Test issue in Jira: {test_key}")
        jira_service.update_issue_summary(test_key, summary)

        # Replace steps: remove all existing ones, then add the new set
        self.remove_all_test_steps(test_issue_id)
        steps_ok = self.add_test_steps(test_key, steps, issue_id=test_issue_id)
        if not steps_ok:
            raise Exception(f"Test issue {test_key} title was updated but one or more steps failed to save in Xray")
        print(f"{Colors.GREEN}Test issue updated: {test_key}{Colors.RESET}")

        return {
            'key': test_key,
            'id': test_issue_id,
            'summary': summary,
            'steps_count': len(steps)
        }

    def create_test_execution(self, project_key: str, test_keys: List[str],
                             summary: str = None, story_key: str = None) -> Dict:
        """
        Create a Test Execution and add tests to it

        Args:
            project_key: Jira project key (e.g., 'AGRDIG')
            test_keys: List of test keys to add to execution
            summary: Test execution summary (optional)
            story_key: Story to link execution to (optional)

        Returns:
            Test execution data
        """
        if not self.token:
            self.authenticate()

        from jira_service import JiraService
        jira_service = JiraService()

        # Create Test Execution issue in Jira
        if not summary:
            summary = f"Test Execution for {story_key}" if story_key else "AI Generated Test Execution"

        print(f"Creating Test Execution: {summary}")

        test_exec = jira_service.create_test_execution(
            project_key=project_key,
            summary=summary,
            story_key=story_key
        )

        test_exec_key = test_exec['key']
        print(f"{Colors.GREEN}Test Execution created: {test_exec_key}{Colors.RESET}")

        # Add tests to execution using Xray API
        self.add_tests_to_execution(test_exec_key, test_keys)

        return {
            'key': test_exec_key,
            'id': test_exec['id'],
            'summary': summary,
            'test_count': len(test_keys)
        }

    def create_sub_test_execution_in_jira(self, project_key: str, story_key: str,
                                         test_keys: List[str], summary: str = None) -> Dict:
        """
        Create a "Sub Test Execution" issue as a subtask of the given story and
        add the given tests to it (Xray execution), so the execution lives at
        story level in the Subtasks panel instead of as a separate top-level
        Test Execution issue.

        Args:
            project_key: Jira project key (e.g., 'AGRDIG')
            story_key: Parent story this sub test execution belongs to
            test_keys: List of test keys to add to the execution
            summary: Sub Test Execution title (defaults to "QA - <story_key>")

        Returns:
            Dict with the created sub test execution's key/id/summary/test_count
        """
        if not self.token:
            self.authenticate()

        from jira_service import JiraService
        jira_service = JiraService()

        if not summary:
            summary = f"QA - {story_key}"

        print(f"Creating Sub Test Execution: {summary}")

        sub_test_exec = jira_service.create_sub_test_execution(
            project_key=project_key,
            story_key=story_key,
            summary=summary
        )

        sub_test_exec_key = sub_test_exec['key']
        print(f"{Colors.GREEN}Sub Test Execution created: {sub_test_exec_key}{Colors.RESET}")

        # Add tests to the sub test execution using Xray API
        self.add_tests_to_execution(sub_test_exec_key, test_keys)

        return {
            'key': sub_test_exec_key,
            'id': sub_test_exec['id'],
            'summary': summary,
            'test_count': len(test_keys)
        }

    def add_tests_to_execution(self, test_exec_key: str, test_keys: List[str]) -> bool:
        """
        Add tests to an existing Test Execution

        Args:
            test_exec_key: Test Execution key
            test_keys: List of test keys to add

        Returns:
            True if successful
        """
        if not self.token:
            self.authenticate()

        url = f"{self.base_url}/testexec/{test_exec_key}/test"

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }

        try:
            response = requests.post(
                url,
                json={"add": test_keys},
                headers=headers,
                timeout=30
            )
            response.raise_for_status()
            print(f"{Colors.GREEN}Added {len(test_keys)} tests to {test_exec_key}{Colors.RESET}")
            return True
        except requests.exceptions.RequestException as e:
            print(f"Error adding tests to execution: {str(e)}")
            return False

    def remove_tests_from_execution(self, test_exec_key: str, test_keys: List[str]) -> bool:
        """
        Remove tests from an existing Test Execution (e.g. when the "unlink"
        push option replaces the tests that were previously part of a story's
        Sub Test Execution).

        Args:
            test_exec_key: Test Execution key
            test_keys: List of test keys to remove

        Returns:
            True if successful
        """
        if not test_keys:
            return True
        if not self.token:
            self.authenticate()

        url = f"{self.base_url}/testexec/{test_exec_key}/test"

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }

        try:
            response = requests.delete(
                url,
                json={"remove": test_keys},
                headers=headers,
                timeout=30
            )
            response.raise_for_status()
            print(f"{Colors.GREEN}Removed {len(test_keys)} tests from {test_exec_key}{Colors.RESET}")
            return True
        except requests.exceptions.RequestException as e:
            print(f"Error removing tests from execution: {str(e)}")
            return False
