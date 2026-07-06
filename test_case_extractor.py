"""
Test Case Extractor Module
Fetches test cases linked to a story and exports to Excel
"""
import requests
from requests.auth import HTTPBasicAuth
from typing import List, Dict
import pandas as pd
from config import Config


class TestCaseExtractor:
    """Extract test cases from Jira story and export to Excel"""
    
    def __init__(self, base_url: str = None, email: str = None, api_token: str = None):
        """Initialize Test Case Extractor"""
        self.base_url = (base_url or Config.JIRA_BASE_URL).rstrip('/')
        self.email = email or Config.JIRA_EMAIL
        self.api_token = api_token or Config.JIRA_API_TOKEN
        self.auth = HTTPBasicAuth(self.email, self.api_token)
        self.headers = {
            "Accept": "application/json",
            "Content-Type": "application/json"
        }
    
    def _make_request(self, method: str, endpoint: str, params: Dict = None) -> Dict:
        """Make HTTP request to Jira API"""
        url = f"{self.base_url}{endpoint}"
        try:
            response = requests.request(
                method=method,
                url=url,
                headers=self.headers,
                auth=self.auth,
                params=params,
                timeout=30
            )
            response.raise_for_status()
            return response.json() if response.text else {}
        except requests.exceptions.RequestException as e:
            raise Exception(f"API request failed: {str(e)}")
    
    def get_linked_test_cases(self, test_execution_key: str, test_case_keys: List[str] = None) -> List[Dict]:
        """
        Get all test cases from a Test Execution or Test Set

        Args:
            test_execution_key: Test Execution or Test Set key (e.g., EAG-3208, EAG-3174)
            test_case_keys: Optional list of test case keys (e.g., ["EAG-3189", "EAG-3190", ...])

        Returns:
            List of test case dictionaries
        """
        test_cases = []

        print(f"Fetching test cases for: {test_execution_key}")

        # If test case keys are provided, fetch them directly
        if test_case_keys:
            print(f"Fetching {len(test_case_keys)} provided test case keys...")
            for test_key in test_case_keys:
                try:
                    test_case = self.get_test_case_details(test_key.strip())
                    test_cases.append(test_case)
                except Exception as e:
                    print(f"Failed to fetch {test_key}: {e}")
            if test_cases:
                print(f"✓ Fetched {len(test_cases)} test cases")
                return test_cases

        # Try Xray Cloud API
        try:
            print("Trying Xray Cloud API...")
            from xray_client import XrayCloudClient

            xray_client = XrayCloudClient()

            # Try as Test Set first, then Test Execution
            try:
                test_keys = xray_client.get_tests_from_test_set(test_execution_key)
            except:
                test_keys = xray_client.get_tests_from_test_execution(test_execution_key)

            if test_keys:
                print(f"✓ Found {len(test_keys)} test keys via Xray API")
                # Fetch full details for each test
                for test_key in test_keys:
                    try:
                        test_case = self.get_test_case_details(test_key)
                        test_cases.append(test_case)
                    except Exception as e:
                        print(f"Failed to fetch {test_key}: {e}")
                return test_cases
        except Exception as e:
            print(f"Xray Cloud API failed: {e}")

        print("No test cases found. Please provide test case keys manually or configure Xray API credentials.")
        return test_cases

    def _get_test_cases_from_links(self, story_key: str) -> List[Dict]:
        """Get test cases from issue links and subtasks"""
        endpoint = f"/rest/api/3/issue/{story_key}"
        params = {"fields": "issuelinks,subtasks,customfield_*", "expand": "names"}

        result = self._make_request("GET", endpoint, params=params)
        fields = result.get('fields', {})

        test_cases = []

        # Check subtasks first
        subtasks = fields.get('subtasks', [])
        for subtask in subtasks:
            issue_type = subtask.get('fields', {}).get('issuetype', {}).get('name', '')
            if 'Test' in issue_type or 'Sub Test Execution' in issue_type:
                test_key = subtask.get('key')
                full_test = self.get_test_case_details(test_key)
                test_cases.append(full_test)

        # Check issue links
        links = fields.get('issuelinks', [])
        for link in links:
            # Check both inward and outward links
            linked_issue = link.get('inwardIssue') or link.get('outwardIssue')
            if linked_issue:
                issue_type = linked_issue.get('fields', {}).get('issuetype', {}).get('name', '')
                if 'Test' in issue_type or 'Sub Test Execution' in issue_type:
                    # Fetch full details of this test case
                    test_key = linked_issue.get('key')
                    full_test = self.get_test_case_details(test_key)
                    test_cases.append(full_test)

        # Check for test execution custom fields that might contain test references
        field_names = result.get('names', {})
        for field_key, field_name in field_names.items():
            if 'test' in field_name.lower() and field_key.startswith('customfield_'):
                field_value = fields.get(field_key)
                if isinstance(field_value, list):
                    for item in field_value:
                        if isinstance(item, dict) and 'key' in item:
                            test_key = item.get('key')
                            try:
                                full_test = self.get_test_case_details(test_key)
                                test_cases.append(full_test)
                            except:
                                pass

        return test_cases
    
    def get_test_case_details(self, test_key: str) -> Dict:
        """
        Get detailed information about a single test case including test steps
        
        Args:
            test_key: Test case key (e.g., EAG-3189)
            
        Returns:
            Test case details with steps
        """
        endpoint = f"/rest/api/3/issue/{test_key}"
        params = {"expand": "renderedFields"}
        
        return self._make_request("GET", endpoint, params=params)
    
    def parse_test_steps(self, test_case_data: Dict) -> List[Dict]:
        """
        Parse test steps from test case data
        
        Args:
            test_case_data: Test case JSON data
            
        Returns:
            List of test steps with Action, Data, Expected Result
        """
        # Test steps might be in different custom fields depending on Jira setup
        # Common field names: customfield_xxxxx for test steps
        fields = test_case_data.get('fields', {})
        
        steps = []
        # You may need to adjust this based on your Jira's custom field configuration
        # Look for test steps in common locations
        for field_name, field_value in fields.items():
            if 'step' in field_name.lower() and isinstance(field_value, list):
                for idx, step in enumerate(field_value, 1):
                    if isinstance(step, dict):
                        steps.append({
                            'Step': idx,
                            'Action': step.get('action', step.get('description', '')),
                            'Data': step.get('data', ''),
                            'Expected Result': step.get('expectedResult', step.get('result', ''))
                        })
        
        return steps

    def export_to_excel(self, story_key: str, test_case_keys: List[str] = None, output_file: str = None) -> str:
        """
        Export all test cases and their steps to Excel

        Args:
            story_key: Story key (e.g., EAG-3208 or EAG-3174)
            test_case_keys: Optional list of test case keys
            output_file: Output Excel file path (optional)

        Returns:
            Path to the generated Excel file
        """
        if output_file is None:
            output_file = f"{story_key}_test_cases.xlsx"

        # Get all test cases
        test_cases = self.get_linked_test_cases(story_key, test_case_keys)

        # Prepare data for Excel
        test_case_summary = []
        all_test_steps = []

        for idx, test_case in enumerate(test_cases, 1):
            fields = test_case.get('fields', {})
            test_key = test_case.get('key', '')

            # Test case summary
            test_case_summary.append({
                'Rank': idx,
                'Key': test_key,
                'Summary': fields.get('summary', ''),
                'Test Type': (fields.get('issuetype') or {}).get('name', ''),
                'Status': (fields.get('status') or {}).get('name', ''),
                'Priority': (fields.get('priority') or {}).get('name', 'N/A')
            })

            # Get test steps for this test case
            steps = self.parse_test_steps(test_case)
            for step in steps:
                step['Test Case Key'] = test_key
                step['Test Case Summary'] = fields.get('summary', '')
                all_test_steps.append(step)

        # Create Excel file with multiple sheets
        with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
            # Sheet 1: Test Case Summary
            df_summary = pd.DataFrame(test_case_summary)
            df_summary.to_excel(writer, sheet_name='Test Case Summary', index=False)

            # Sheet 2: Test Steps Details
            if all_test_steps:
                df_steps = pd.DataFrame(all_test_steps)
                # Reorder columns
                column_order = ['Test Case Key', 'Test Case Summary', 'Step', 'Action', 'Data', 'Expected Result']
                df_steps = df_steps[[col for col in column_order if col in df_steps.columns]]
                df_steps.to_excel(writer, sheet_name='Test Steps', index=False)

        return output_file
