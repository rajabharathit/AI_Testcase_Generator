"""
Test script to verify Xray Cloud API connection and credentials
Run this to diagnose Xray API issues
"""
import requests
from config import Config

def test_xray_authentication():
    """Test Xray API authentication"""
    print("=" * 60)
    print("Testing Xray Cloud API Authentication")
    print("=" * 60)
    
    # Check credentials
    print("\n1. Checking credentials...")
    if not Config.XRAY_CLIENT_ID:
        print("❌ XRAY_CLIENT_ID is not set in .env file")
        return False
    if not Config.XRAY_CLIENT_SECRET:
        print("❌ XRAY_CLIENT_SECRET is not set in .env file")
        return False
    
    print(f"✅ XRAY_CLIENT_ID: {Config.XRAY_CLIENT_ID[:10]}...")
    print(f"✅ XRAY_CLIENT_SECRET: {'*' * 20}")
    
    # Test authentication
    print("\n2. Testing authentication...")
    auth_url = "https://xray.cloud.getxray.app/api/v2/authenticate"
    
    payload = {
        "client_id": Config.XRAY_CLIENT_ID,
        "client_secret": Config.XRAY_CLIENT_SECRET
    }
    
    try:
        response = requests.post(auth_url, json=payload, timeout=30)
        print(f"Response Status: {response.status_code}")
        
        if response.status_code == 200:
            token = response.text.strip('"')
            print(f"✅ Authentication successful!")
            print(f"✅ Token received: {token[:20]}...")
            return token
        else:
            print(f"❌ Authentication failed!")
            print(f"Response: {response.text}")
            return None
            
    except Exception as e:
        print(f"❌ Error during authentication: {str(e)}")
        return None


def test_graphql_query(token, test_execution_key="EAG-3394"):
    """Test a simple GraphQL query"""
    print("\n" + "=" * 60)
    print(f"Testing GraphQL Query for Test Execution: {test_execution_key}")
    print("=" * 60)
    
    if not token:
        print("❌ No token available. Skipping GraphQL test.")
        return False
    
    graphql_url = "https://xray.cloud.getxray.app/api/v2/graphql"
    
    # Simple query to get test execution info
    query = """
    query($jql: String!) {
        getTestExecutions(jql: $jql, limit: 1) {
            total
            results {
                issueId
                jira(fields: ["key", "summary"])
            }
        }
    }
    """
    
    variables = {
        "jql": f"key = {test_execution_key}"
    }
    
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    print(f"\n1. Sending GraphQL query...")
    print(f"   URL: {graphql_url}")
    print(f"   JQL: key = {test_execution_key}")
    
    try:
        response = requests.post(
            graphql_url,
            json={"query": query, "variables": variables},
            headers=headers,
            timeout=30
        )
        
        print(f"\n2. Response Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            
            # Check for GraphQL errors
            if 'errors' in data:
                print(f"❌ GraphQL Errors:")
                for error in data['errors']:
                    print(f"   - {error.get('message', 'Unknown error')}")
                return False
            
            # Check results
            results = data.get('data', {}).get('getTestExecutions', {})
            total = results.get('total', 0)
            
            print(f"✅ Query successful!")
            print(f"✅ Total test executions found: {total}")
            
            if results.get('results'):
                te = results['results'][0]
                print(f"✅ Test Execution ID: {te.get('issueId')}")
                jira_info = te.get('jira', {})
                print(f"✅ Key: {jira_info.get('key')}")
                print(f"✅ Summary: {jira_info.get('summary')}")
            
            return True
        else:
            print(f"❌ HTTP Error: {response.status_code}")
            print(f"Response: {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ Error during GraphQL query: {str(e)}")
        import traceback
        print(traceback.format_exc())
        return False


def test_get_test_runs(token, test_execution_key="EAG-3394"):
    """Test fetching test runs from test execution"""
    print("\n" + "=" * 60)
    print(f"Testing Fetch Test Runs from: {test_execution_key}")
    print("=" * 60)
    
    if not token:
        print("❌ No token available. Skipping test runs fetch.")
        return False
    
    graphql_url = "https://xray.cloud.getxray.app/api/v2/graphql"
    
    # Query to get test runs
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
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    try:
        response = requests.post(
            graphql_url,
            json={"query": query, "variables": variables},
            headers=headers,
            timeout=30
        )
        
        print(f"Response Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            
            if 'errors' in data:
                print(f"❌ GraphQL Errors:")
                for error in data['errors']:
                    print(f"   - {error.get('message')}")
                return False
            
            results = data.get('data', {}).get('getTestExecutions', {}).get('results', [])
            
            if results:
                test_runs = results[0].get('testRuns', {})
                total_runs = test_runs.get('total', 0)
                print(f"✅ Total test runs found: {total_runs}")
                
                test_run_list = test_runs.get('results', [])
                print(f"✅ Test cases in execution:")
                for idx, run in enumerate(test_run_list[:5], 1):  # Show first 5
                    test = run.get('test', {})
                    jira_info = test.get('jira', {})
                    print(f"   {idx}. {jira_info.get('key')} - {jira_info.get('summary')}")
                
                if len(test_run_list) > 5:
                    print(f"   ... and {len(test_run_list) - 5} more")
                
                return True
            else:
                print(f"❌ No test execution found with key: {test_execution_key}")
                return False
        else:
            print(f"❌ HTTP Error: {response.status_code}")
            print(f"Response: {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        return False


if __name__ == "__main__":
    print("\n🧪 XRAY CLOUD API DIAGNOSTIC TEST\n")
    
    # Test 1: Authentication
    token = test_xray_authentication()
    
    if token:
        # Test 2: Simple GraphQL query
        test_graphql_query(token)
        
        # Test 3: Fetch test runs
        test_get_test_runs(token)
    
    print("\n" + "=" * 60)
    print("Test Complete!")
    print("=" * 60)
