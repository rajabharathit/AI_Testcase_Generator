"""
Jira API Service Module
Handles all interactions with Jira REST APIs
"""
import requests
from typing import Dict, List, Optional, Any
from requests.auth import HTTPBasicAuth
from config import Config
import time

# ANSI color codes for console output
class Colors:
    GREEN = '\033[92m'
    CYAN = '\033[96m'
    YELLOW = '\033[93m'
    RESET = '\033[0m'


class JiraService:
    """Service class to interact with Jira APIs"""
    
    def __init__(self, base_url: str = None, email: str = None, api_token: str = None):
        """
        Initialize Jira Service

        Args:
            base_url: Jira base URL (e.g., https://your-domain.atlassian.net)
            email: Jira account email
            api_token: Jira API token
        """
        self.base_url = (base_url or Config.JIRA_BASE_URL).rstrip('/')
        self.email = email or Config.JIRA_EMAIL
        self.api_token = api_token or Config.JIRA_API_TOKEN
        self.auth = HTTPBasicAuth(self.email, self.api_token)
        self.headers = {
            "Accept": "application/json",
            "Content-Type": "application/json"
        }
        self._authenticated = False
    
    def _make_request(self, method: str, endpoint: str, params: Dict = None, data: Dict = None) -> Dict:
        """
        Make HTTP request to Jira API

        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint
            params: Query parameters
            data: Request body data

        Returns:
            Response JSON data

        Raises:
            Exception: If request fails
        """
        url = f"{self.base_url}{endpoint}"

        try:
            response = requests.request(
                method=method,
                url=url,
                headers=self.headers,
                auth=self.auth,
                params=params,
                json=data,
                timeout=30
            )
            response.raise_for_status()

            # Print authentication success only once on first successful request
            if not self._authenticated:
                print(f"{Colors.GREEN}✓ Authenticated with JIRA API{Colors.RESET}\n")
                self._authenticated = True

            return response.json() if response.text else {}
        except requests.exceptions.RequestException as e:
            raise Exception(f"API request failed: {str(e)}")
    
    def get_sprint(self, sprint_id: int) -> Dict:
        """
        Get sprint details
        
        Args:
            sprint_id: Sprint ID
            
        Returns:
            Sprint data
        """
        endpoint = f"/rest/agile/1.0/sprint/{sprint_id}"
        return self._make_request("GET", endpoint)
    
    def get_sprint_issues(self, sprint_id: int, start_at: int = 0, max_results: int = 50, 
                          jql: str = None, fields: List[str] = None) -> Dict:
        """
        Get issues in a sprint
        
        Args:
            sprint_id: Sprint ID
            start_at: Starting index for pagination
            max_results: Maximum results to return
            jql: Additional JQL filter
            fields: List of fields to return
            
        Returns:
            Issues data with pagination info
        """
        endpoint = f"/rest/agile/1.0/sprint/{sprint_id}/issue"
        params = {
            "startAt": start_at,
            "maxResults": max_results
        }
        
        if jql:
            params["jql"] = jql
        if fields:
            params["fields"] = ",".join(fields)
        
        return self._make_request("GET", endpoint, params=params)
    
    def get_issue(self, issue_key: str, fields: List[str] = None, expand: List[str] = None) -> Dict:
        """
        Get issue details

        Args:
            issue_key: Issue key (e.g., PROJ-123)
            fields: List of fields to return
            expand: List of entities to expand

        Returns:
            Issue data
        """
        start_time = time.time()

        params = {}

        if fields:
            params["fields"] = ",".join(fields)
        if expand:
            params["expand"] = ",".join(expand)

        # Try API v3 first, fallback to v2 if needed
        try:
            endpoint = f"/rest/api/3/issue/{issue_key}"
            result = self._make_request("GET", endpoint, params=params)
            # Store timing in instance variable for combined log
            self._story_fetch_time = time.time() - start_time
            return result
        except Exception as e:
            if "404" in str(e) or "400" in str(e):
                # Try API v2 as fallback
                try:
                    endpoint = f"/rest/api/2/issue/{issue_key}"
                    result = self._make_request("GET", endpoint, params=params)
                    # Store timing in instance variable for combined log
                    self._story_fetch_time = time.time() - start_time
                    return result
                except Exception:
                    # Re-raise the original exception
                    raise e
            else:
                raise e

    def search_issues(self, jql: str, start_at: int = 0, max_results: int = 50,
                     fields: List[str] = None, expand: List[str] = None) -> Dict:
        """
        Search for issues using JQL

        Args:
            jql: JQL query string
            start_at: Starting index for pagination
            max_results: Maximum results to return
            fields: List of fields to return
            expand: List of entities to expand

        Returns:
            Search results with pagination info
        """
        # Use the new API v3 search/jql endpoint (API v2 search has been deprecated)
        params = {
            "jql": jql,
            "startAt": start_at,
            "maxResults": max_results
        }

        if fields:
            # Join fields as comma-separated string for GET request
            params["fields"] = ",".join(fields) if isinstance(fields, list) else fields
        if expand:
            params["expand"] = ",".join(expand) if isinstance(expand, list) else expand

        # Make GET request to API v3 search/jql endpoint
        url = f"{self.base_url}/rest/api/3/search/jql"

        try:
            response = requests.get(
                url,
                headers=self.headers,
                auth=self.auth,
                params=params,
                timeout=30
            )
            response.raise_for_status()
            return response.json() if response.text else {}
        except requests.exceptions.HTTPError as e:
            # Provide detailed error message
            error_detail = ""
            try:
                error_detail = e.response.json()
            except:
                error_detail = e.response.text
            raise Exception(f"JQL Search failed: {e}. Details: {error_detail}")

    def get_all_sprints(self, board_id: int, state: str = None, start_at: int = 0,
                        max_results: int = 50) -> Dict:
        """
        Get all sprints for a board

        Args:
            board_id: Board ID
            state: Sprint state filter (active, closed, future)
            start_at: Starting index for pagination
            max_results: Maximum results to return

        Returns:
            Sprints data with pagination info
        """
        endpoint = f"/rest/agile/1.0/board/{board_id}/sprint"
        params = {
            "startAt": start_at,
            "maxResults": max_results
        }

        if state:
            params["state"] = state

        return self._make_request("GET", endpoint, params=params)

    def get_all_boards(self, start_at: int = 0, max_results: int = 50,
                       project_key_or_id: str = None) -> Dict:
        """
        Get all boards

        Args:
            start_at: Starting index for pagination
            max_results: Maximum results to return
            project_key_or_id: Filter by project key or ID

        Returns:
            Boards data with pagination info
        """
        endpoint = "/rest/agile/1.0/board"
        params = {
            "startAt": start_at,
            "maxResults": max_results
        }

        if project_key_or_id:
            params["projectKeyOrId"] = project_key_or_id

        return self._make_request("GET", endpoint, params=params)
