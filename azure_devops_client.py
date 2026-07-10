"""
Azure DevOps Test Case Client
Fetches test cases with steps from Azure DevOps Test Plans
"""
import requests
import base64
import re
import html
from typing import Dict, List
from config import Config


class AzureDevOpsClient:
    """Client for Azure DevOps Test Management API"""

    def __init__(self, organization: str = None, project: str = None, pat: str = None):
        self.organization = organization or Config.AZURE_DEVOPS_ORG
        self.project = project or Config.AZURE_DEVOPS_PROJECT
        self.pat = pat or Config.AZURE_DEVOPS_PAT

        auth_bytes = f":{self.pat}".encode('ascii')
        auth_header = base64.b64encode(auth_bytes).decode('ascii')

        self.headers = {
            "Authorization": f"Basic {auth_header}",
            "Content-Type": "application/json"
        }

        self.base_url = f"https://dev.azure.com/{self.organization}/{self.project}/_apis"
    
    def get_test_suites(self, plan_id: int) -> List[Dict]:
        """Get all test suites in a test plan"""
        url = f"{self.base_url}/testplan/Plans/{plan_id}/suites?api-version=7.1-preview.1"

        try:
            response = requests.get(url, headers=self.headers, timeout=30)
            response.raise_for_status()
            data = response.json()

            suites = data.get('value', [])
            print(f"✓ Found {len(suites)} test suites in plan {plan_id}")
            return suites
        except Exception as e:
            print(f"Failed to get test suites: {e}")
            return []

    def get_test_cases_in_suite(self, plan_id: int, suite_id: int) -> List[Dict]:
        """Get all test cases in a test suite"""
        url = f"{self.base_url}/test/plans/{plan_id}/suites/{suite_id}/testcases?api-version=7.0"

        try:
            response = requests.get(url, headers=self.headers, timeout=30)
            response.raise_for_status()
            data = response.json()

            test_cases = []
            for item in data.get('value', []):
                tc = item.get('testCase', {})
                tc_id = tc.get('id')
                tc_name = tc.get('name', 'N/A')

                if tc_id:
                    test_cases.append({'id': tc_id, 'name': tc_name})

            return test_cases
        except Exception as e:
            print(f"Failed to get test cases from suite {suite_id}: {e}")
            return []
    
    def get_test_case_with_steps(self, test_case_id: int) -> Dict:
        """Get full test case details including steps"""
        url = f"{self.base_url}/wit/workitems/{test_case_id}?$expand=all&api-version=7.0"

        try:
            response = requests.get(url, headers=self.headers, timeout=30)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"Failed to get test case {test_case_id}: {e}")
            return {}
    
    def parse_test_steps(self, test_case_data: Dict) -> List[Dict]:
        """Parse test steps from test case work item"""
        fields = test_case_data.get('fields', {})
        steps_html = fields.get('Microsoft.VSTS.TCM.Steps', '')

        if not steps_html:
            return []

        steps = []
        step_pattern = r'<step[^>]*id="(\d+)"[^>]*>.*?<parameterizedString[^>]*>(.*?)</parameterizedString>.*?<parameterizedString[^>]*>(.*?)</parameterizedString>'
        matches = re.findall(step_pattern, steps_html, re.DOTALL)

        for idx, (_, action, expected) in enumerate(sorted(matches, key=lambda x: int(x[0])), start=1):
            # Decode HTML entities (double decode for double-encoded content)
            action_clean = html.unescape(html.unescape(action))
            expected_clean = html.unescape(html.unescape(expected))

            # Remove HTML tags
            action_clean = re.sub(r'<[^>]+>', '', action_clean)
            expected_clean = re.sub(r'<[^>]+>', '', expected_clean)

            # Normalize whitespace
            action_clean = ' '.join(action_clean.split())
            expected_clean = ' '.join(expected_clean.split())

            steps.append({
                'Step': idx,
                'Action': action_clean,
                'Expected Result': expected_clean
            })

        return steps

    def get_all_test_cases_from_plan(self, plan_id: int) -> List[Dict]:
        """Get ALL test cases from all suites in a test plan"""
        import time
        from datetime import datetime

        start_time = time.time()
        print(f"\n{'='*80}")
        print(f"🚀 Starting Test Case Extraction")
        print(f"{'='*80}")
        print(f"📅 Start Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"📋 Test Plan ID: {plan_id}")
        print(f"{'='*80}\n")

        # Step 1: Get all suites in the plan
        suite_start = time.time()
        print("Step 1: Fetching Test Suites...")
        suites = self.get_test_suites(plan_id)
        suite_time = time.time() - suite_start

        if not suites:
            print("❌ No test suites found!")
            return []

        print(f"✓ Fetched {len(suites)} suites in {suite_time:.2f} seconds\n")

        # Step 2: Collect all unique test case IDs from all suites
        tc_collection_start = time.time()
        print("Step 2: Collecting Test Case IDs from all suites...")
        all_test_case_ids = set()

        for idx, suite in enumerate(suites, 1):
            suite_id = suite.get('id')
            suite_name = suite.get('name', 'Unknown')
            print(f"  [{idx}/{len(suites)}] 📁 {suite_name} (ID: {suite_id})...", end='')

            suite_fetch_start = time.time()
            test_cases = self.get_test_cases_in_suite(plan_id, suite_id)
            suite_fetch_time = time.time() - suite_fetch_start

            for tc in test_cases:
                tc_id = tc.get('id')
                if tc_id:
                    all_test_case_ids.add(tc_id)

            print(f" ✓ {len(test_cases)} test cases ({suite_fetch_time:.2f}s)")

        tc_collection_time = time.time() - tc_collection_start
        print(f"\n✓ Collected {len(all_test_case_ids)} unique test case IDs in {tc_collection_time:.2f} seconds\n")

        # Step 3: Fetch details for all unique test cases
        tc_details_start = time.time()
        print(f"Step 3: Fetching detailed test case information (Steps, Actions, Expected Results)...")
        detailed_test_cases = []

        for idx, tc_id in enumerate(sorted(all_test_case_ids), 1):
            print(f"  [{idx}/{len(all_test_case_ids)}] Fetching TC {tc_id}...", end='')
            tc_start = time.time()
            tc_details = self.get_test_case_with_steps(tc_id)
            tc_fetch_time = time.time() - tc_start

            if tc_details:
                fields = tc_details.get('fields', {})
                steps = self.parse_test_steps(tc_details)

                detailed_test_cases.append({
                    'id': tc_id,
                    'title': fields.get('System.Title', 'N/A'),
                    'state': fields.get('System.State', 'N/A'),
                    'priority': fields.get('Microsoft.VSTS.Common.Priority', 'N/A'),
                    'assigned_to': fields.get('System.AssignedTo', {}).get('displayName', 'Unassigned'),
                    'steps': steps,
                    'step_count': len(steps)
                })
                print(f" ✓ {len(steps)} steps ({tc_fetch_time:.2f}s)")
            else:
                print(f" ✗ Failed ({tc_fetch_time:.2f}s)")

        tc_details_time = time.time() - tc_details_start
        total_time = time.time() - start_time

        # Summary
        print(f"\n{'='*80}")
        print(f"✅ EXTRACTION COMPLETE!")
        print(f"{'='*80}")
        print(f"📊 Summary:")
        print(f"   • Total Test Suites: {len(suites)}")
        print(f"   • Total Test Cases: {len(detailed_test_cases)}")
        print(f"   • Total Test Steps: {sum(tc.get('step_count', 0) for tc in detailed_test_cases)}")
        print(f"\n⏱️  Time Breakdown:")
        print(f"   • Fetch Suites: {suite_time:.2f}s")
        print(f"   • Collect Test Case IDs: {tc_collection_time:.2f}s")
        print(f"   • Fetch Test Case Details: {tc_details_time:.2f}s")
        print(f"   • TOTAL TIME: {total_time:.2f}s ({total_time/60:.2f} minutes)")
        print(f"\n📅 End Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*80}\n")

        # Return test cases and metadata
        return {
            'test_cases': detailed_test_cases,
            'total_suites': len(suites),
            'total_test_cases': len(detailed_test_cases),
            'total_steps': sum(tc.get('step_count', 0) for tc in detailed_test_cases),
            'execution_time': total_time
        }

    def export_to_excel(self, test_cases: List[Dict], output_file: str = None, story_id: str = None) -> str:
        """Export test cases with steps to Excel"""
        import pandas as pd
        from datetime import datetime

        if not output_file:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = f"azure_devops_test_cases_{timestamp}.xlsx"

        rows = []

        for tc_idx, tc in enumerate(test_cases, start=1):
            tc_id = tc.get('id')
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
                        'Expected Result': step.get('Expected Result') if step.get('Expected Result') else ''
                    })

            # Add blank row between test cases
            if tc_idx < len(test_cases):
                rows.append({k: '' for k in ['RecID', 'Story ID', 'Test Case ID', 'Title', 'Step #', 'Action', 'Expected Result']})

        df = pd.DataFrame(rows)

        with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Test Cases', index=False)

            worksheet = writer.sheets['Test Cases']
            for idx, col in enumerate(df.columns):
                max_length = max(df[col].astype(str).apply(len).max(), len(col)) + 2
                worksheet.column_dimensions[chr(65 + idx)].width = min(max_length, 80)

        print(f"\n✓ Excel file created: {output_file}")
        return output_file
