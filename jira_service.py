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

    # ========== EPIC OPERATIONS ==========

    def get_epic(self, epic_key: str) -> Optional[Dict]:
        """
        Get epic details by key

        Args:
            epic_key: Epic key (e.g., 'AGRDIG-1000')

        Returns:
            Epic data or None if not found
        """
        try:
            return self.get_issue(epic_key)
        except Exception as e:
            print(f"Error fetching epic {epic_key}: {e}")
            return None

    def get_stories_in_epic(self, epic_key: str,
                           max_results: int = 100) -> List[Dict]:
        """
        Get all stories in an epic

        Args:
            epic_key: Epic key (e.g., 'AGRDIG-1000')
            max_results: Maximum number of results per page

        Returns:
            List of story issues
        """
        try:
            # Try multiple JQL queries for epic link (different Jira versions)
            jql_queries = [
                f'parent = {epic_key}',  # Newer Jira
                f'"Epic Link" = {epic_key}',  # Older Jira
                f'cf[10014] = {epic_key}'  # Custom field
            ]

            all_stories = []

            for jql in jql_queries:
                try:
                    start_at = 0

                    while True:
                        result = self.search_issues(
                            jql=jql,
                            start_at=start_at,
                            max_results=max_results,
                            fields=['*all']  # Request all fields
                        )

                        if not result or 'issues' not in result:
                            break

                        issues = result['issues']
                        if not issues:
                            break

                        # Add unique stories only
                        for issue in issues:
                            issue_key = issue.get('key')
                            if issue_key:
                                # Check if already in list
                                if not any(s.get('key') == issue_key for s in all_stories):
                                    all_stories.append(issue)

                        # Check if there are more results
                        total = result.get('total', 0)
                        if start_at + max_results >= total:
                            break

                        start_at += max_results

                    # If we found stories, no need to try other queries
                    if all_stories:
                        print(f"Found {len(all_stories)} stories using JQL: {jql}")
                        break

                except Exception as e:
                    # Try next JQL query
                    print(f"JQL query failed ({jql}): {e}")
                    continue

            return all_stories

        except Exception as e:
            print(f"Error fetching stories in epic {epic_key}: {e}")
            import traceback
            traceback.print_exc()
            return []

    def get_epic_summary(self, epic_key: str) -> Dict:
        """
        Get epic summary with story count and preview

        Args:
            epic_key: Epic key (e.g., 'AGRDIG-1000')

        Returns:
            Dict with epic details and story summary
        """
        try:
            # Get epic details
            epic = self.get_epic(epic_key)
            if not epic:
                return {'error': 'Epic not found'}

            fields = epic.get('fields', {})

            # Try multiple methods to get child stories
            stories = []

            # Method 1: Check subtasks field (for child issues)
            subtasks = fields.get('subtasks', [])
            if subtasks:
                print(f"Found {len(subtasks)} subtasks in epic")
                # Fetch full details for each subtask
                for subtask in subtasks:
                    subtask_key = subtask.get('key')
                    if subtask_key:
                        try:
                            full_issue = self.get_issue(subtask_key)
                            if full_issue:
                                stories.append(full_issue)
                        except Exception as e:
                            print(f"Could not fetch subtask {subtask_key}: {e}")

            # Method 2: Check issue links (for "relates to" or other link types)
            if not stories:
                issue_links = fields.get('issuelinks', [])
                print(f"Found {len(issue_links)} issue links")
                for link in issue_links:
                    # Check both inward and outward issues
                    linked_issue = link.get('inwardIssue') or link.get('outwardIssue')
                    if linked_issue:
                        linked_key = linked_issue.get('key')
                        if linked_key:
                            try:
                                full_issue = self.get_issue(linked_key)
                                if full_issue:
                                    stories.append(full_issue)
                            except Exception as e:
                                print(f"Could not fetch linked issue {linked_key}: {e}")

            # Method 3: Use JQL search (Epic Link or parent relationship)
            if not stories:
                stories = self.get_stories_in_epic(epic_key)

            return {
                'epic_key': epic_key,
                'epic_name': fields.get('summary', ''),
                'description': fields.get('description', ''),
                'status': fields.get('status', {}).get('name', ''),
                'story_count': len(stories),
                'stories': stories
            }

        except Exception as e:
            print(f"Error getting epic summary: {e}")
            import traceback
            traceback.print_exc()
            return {'error': str(e)}

    # ========== TEST CREATION OPERATIONS ==========

    def create_test_issue(self, project_key: str, summary: str,
                         description: str = "", story_key: str = None) -> Dict:
        """
        Create a Test type issue in Jira

        Args:
            project_key: Project key (e.g., 'AGRDIG')
            summary: Test title
            description: Test description
            story_key: Story to link to (optional)

        Returns:
            Created issue data
        """
        endpoint = "/rest/api/3/issue"

        payload = {
            "fields": {
                "project": {
                    "key": project_key
                },
                "summary": summary,
                "description": {
                    "type": "doc",
                    "version": 1,
                    "content": [
                        {
                            "type": "paragraph",
                            "content": [
                                {
                                    "type": "text",
                                    "text": description
                                }
                            ]
                        }
                    ]
                },
                "issuetype": {
                    "name": "Test"
                }
            }
        }

        try:
            response = self._make_request("POST", endpoint, data=payload)

            # Link to story if provided
            if story_key and 'key' in response:
                self.link_issue(response['key'], story_key, link_type="Tests")

            return response

        except Exception as e:
            raise Exception(f"Failed to create test issue: {str(e)}")

    def create_test_execution(self, project_key: str, summary: str,
                             story_key: str = None) -> Dict:
        """
        Create a Test Execution issue in Jira

        Args:
            project_key: Project key (e.g., 'AGRDIG')
            summary: Test execution title
            story_key: Story to link to (optional)

        Returns:
            Created issue data
        """
        endpoint = "/rest/api/3/issue"

        payload = {
            "fields": {
                "project": {
                    "key": project_key
                },
                "summary": summary,
                "issuetype": {
                    "name": "Test Execution"
                }
            }
        }

        try:
            response = self._make_request("POST", endpoint, data=payload)

            # Link to story if provided
            if story_key and 'key' in response:
                self.link_issue(response['key'], story_key, link_type="Tests")

            return response

        except Exception as e:
            raise Exception(f"Failed to create test execution: {str(e)}")

    def link_issue(self, issue_key: str, linked_issue_key: str,
                  link_type: str = "Tests") -> bool:
        """
        Create a link between two issues

        Args:
            issue_key: Source issue key
            linked_issue_key: Target issue key to link to
            link_type: Link type name (default: "Tests")

        Returns:
            True if successful
        """
        endpoint = "/rest/api/3/issueLink"

        payload = {
            "type": {
                "name": link_type
            },
            "inwardIssue": {
                "key": issue_key
            },
            "outwardIssue": {
                "key": linked_issue_key
            }
        }

        try:
            self._make_request("POST", endpoint, data=payload)
            return True
        except Exception as e:
            print(f"Warning: Failed to link {issue_key} to {linked_issue_key}: {str(e)}")
            return False
