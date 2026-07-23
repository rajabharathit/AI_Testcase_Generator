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
            print(f"{Colors.GREEN}✓ Authenticated with Xray Cloud API{Colors.RESET}\n")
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
        print(f"{Colors.GREEN}✓ Excel file created: {output_file}{Colors.RESET}\n")
        return output_file
