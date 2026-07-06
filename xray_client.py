"""
Xray Cloud API Client
Documentation: https://docs.getxray.app/display/XRAYCLOUD/Authentication+-+REST+v2
"""
import requests
from typing import Dict, List
from config import Config


class XrayCloudClient:
    """Client for Xray Cloud API"""
    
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
            print(f"✓ Authenticated with Xray Cloud API")
            return self.token
        except requests.exceptions.RequestException as e:
            raise Exception(f"Xray authentication failed: {str(e)}")
    
    def get_tests_from_test_set(self, test_set_key: str) -> List[str]:
        """
        Get all test keys from a Test Set using GraphQL
        
        Args:
            test_set_key: Test Set key (e.g., EAG-3174)
            
        Returns:
            List of test case keys
        """
        if not self.token:
            self.authenticate()
        
        query = """
        query {
            getTestSets(jql: "key = %s", limit: 1) {
                total
                results {
                    issueId
                    jira(fields: ["key"])
                    tests {
                        total
                        results {
                            issueId
                            jira(fields: ["key", "summary"])
                        }
                    }
                }
            }
        }
        """ % test_set_key
        
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }
        
        try:
            response = requests.post(
                self.graphql_url,
                json={"query": query},
                headers=headers,
                timeout=30
            )
            response.raise_for_status()
            data = response.json()
            
            # Extract test keys from response
            test_keys = []
            results = data.get('data', {}).get('getTestSets', {}).get('results', [])
            
            if results:
                tests = results[0].get('tests', {}).get('results', [])
                for test in tests:
                    test_key = test.get('jira', {}).get('key')
                    if test_key:
                        test_keys.append(test_key)
            
            print(f"✓ Found {len(test_keys)} tests in Test Set {test_set_key}")
            return test_keys
            
        except requests.exceptions.RequestException as e:
            raise Exception(f"Failed to get tests from Test Set: {str(e)}")
    
    def get_tests_from_test_execution(self, test_execution_key: str) -> List[str]:
        """
        Get all test keys from a Test Execution using GraphQL
        
        Args:
            test_execution_key: Test Execution key (e.g., EAG-3208)
            
        Returns:
            List of test case keys
        """
        if not self.token:
            self.authenticate()
        
        query = """
        query {
            getTestExecutions(jql: "key = %s", limit: 1) {
                total
                results {
                    issueId
                    jira(fields: ["key"])
                    testRuns {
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
        """ % test_execution_key
        
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }
        
        try:
            response = requests.post(
                self.graphql_url,
                json={"query": query},
                headers=headers,
                timeout=30
            )
            response.raise_for_status()
            data = response.json()
            
            # Extract test keys from response
            test_keys = []
            results = data.get('data', {}).get('getTestExecutions', {}).get('results', [])
            
            if results:
                test_runs = results[0].get('testRuns', {}).get('results', [])
                for test_run in test_runs:
                    test_key = test_run.get('test', {}).get('jira', {}).get('key')
                    if test_key:
                        test_keys.append(test_key)
            
            print(f"✓ Found {len(test_keys)} tests in Test Execution {test_execution_key}")
            return test_keys
            
        except requests.exceptions.RequestException as e:
            raise Exception(f"Failed to get tests from Test Execution: {str(e)}")
