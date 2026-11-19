"""
Jira API Service Module
Handles all interactions with Jira REST APIs
"""
import requests
from typing import Dict, List, Optional, Any
from requests.auth import HTTPBasicAuth
from concurrent.futures import ThreadPoolExecutor, as_completed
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
        # Reuse one HTTP connection (TCP/TLS) across every request made by this
        # instance instead of opening/closing a new connection per call -
        # this instance lives for the whole Streamlit session.
        self._session = requests.Session()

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
            response = self._session.request(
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
                print(f"{Colors.GREEN}Authenticated with JIRA API{Colors.RESET}\n")
                self._authenticated = True

            return response.json() if response.text else {}
        except requests.exceptions.RequestException as e:
            raise Exception(f"API request failed: {str(e)}")
    
    def get_all_projects(self) -> List[Dict]:
        """
        Get all projects visible to the authenticated user

        Returns:
            List of project dicts (key, name, etc.)
        """
        endpoint = "/rest/api/3/project/search"
        all_projects = []
        start_at = 0
        max_results = 50

        while True:
            result = self._make_request("GET", endpoint, params={
                "startAt": start_at,
                "maxResults": max_results
            })
            values = result.get("values", [])
            all_projects.extend(values)

            if result.get("isLast", True) or not values:
                break
            start_at += max_results

        return all_projects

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
                     fields: List[str] = None, expand: List[str] = None,
                     nextPageToken: str = None) -> Dict:
        """
        Search for issues using JQL

        Args:
            jql: JQL query string
            start_at: Starting index for pagination (ignored by the new
                search/jql endpoint once nextPageToken is used)
            max_results: Maximum results to return per page
            fields: List of fields to return
            expand: List of entities to expand
            nextPageToken: Token returned by a previous call, used to fetch
                the next page of results (new search/jql API paginates via
                this token rather than startAt/total)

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
        if nextPageToken:
            params["nextPageToken"] = nextPageToken

        # Make GET request to API v3 search/jql endpoint
        url = f"{self.base_url}/rest/api/3/search/jql"

        try:
            response = self._session.get(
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

    def find_similar_stories_in_jira(self, story_key: str, max_results: int = 10, use_ai_similarity: bool = True) -> List[Dict]:
        """
        Find similar stories in Jira based on semantic content similarity using AI embeddings

        Args:
            story_key: The story key to find similar stories for
            max_results: Maximum number of similar stories to return
            use_ai_similarity: Use AI embeddings for semantic similarity (default: True)

        Returns:
            List of similar stories with basic information and similarity scores
        """
        try:
            print(f"[DEBUG] Finding similar stories for: {story_key}")

            # Validate input
            if not story_key or not isinstance(story_key, str):
                raise ValueError(f"Invalid story_key: {story_key}")

            # First, get the current story details
            print(f"[DEBUG] Fetching story from Jira...")
            story_data = self.get_issue(story_key)

            if not story_data:
                raise Exception(f"Could not fetch story {story_key} from Jira")

            fields = story_data.get('fields', {})

            if not fields:
                raise Exception(f"No fields found in story data for {story_key}")

            # Extract story content for semantic comparison
            story_title = fields.get('summary', '')
            story_description = self._extract_text_from_adf(fields.get('description', ''))

            # Try to get acceptance criteria from common custom fields
            story_ac = ''
            for ac_field in ['customfield_10091', 'customfield_10092', 'customfield_10093']:
                if ac_field in fields and fields[ac_field]:
                    story_ac = self._extract_text_from_adf(fields[ac_field])
                    if story_ac:
                        break

            # Combine all content for semantic understanding
            current_story_content = f"Title: {story_title}\n\nDescription: {story_description}\n\nAcceptance Criteria: {story_ac}"

            print(f"[DEBUG] Current story content length: {len(current_story_content)} characters")

            # Get project and issue type for filtering
            project_key = story_key.split('-')[0]
            issue_type = fields.get('issuetype', {}).get('name', 'Story')

            # Build JQL to get all stories from the same project (broad search)
            jql = f'project = {project_key} AND type = "{issue_type}" AND key != {story_key} ORDER BY created DESC'

            print(f"[DEBUG] Fetching candidate stories from project {project_key}...")

            # Fetch candidate stories (limit to reasonable number for AI comparison)
            search_result = self.search_issues(
                jql=jql,
                max_results=min(100, max_results * 10),  # Fetch more candidates for AI filtering
                fields=['summary', 'description', 'status', 'priority', 'labels', 'components', 'created', 'updated',
                       'customfield_10091', 'customfield_10092', 'customfield_10093']
            )

            candidate_stories = search_result.get('issues', [])
            print(f"[DEBUG] Found {len(candidate_stories)} candidate stories")

            if not candidate_stories:
                print(f"[WARNING] No candidate stories found in project {project_key}")
                return []

            # Calculate semantic similarity for each candidate
            if use_ai_similarity:
                similar_stories = self._calculate_ai_similarity(
                    current_story_content,
                    candidate_stories,
                    max_results
                )
            else:
                # Fallback to simple text matching
                similar_stories = self._calculate_text_similarity(
                    current_story_content,
                    candidate_stories,
                    max_results
                )

            print(f"[DEBUG] Successfully found {len(similar_stories)} similar stories")

            return similar_stories

        except Exception as e:
            print(f"[ERROR] Exception in find_similar_stories_in_jira: {str(e)}")
            import traceback
            traceback.print_exc()
            raise Exception(f"Error finding similar stories: {str(e)}")

    def _extract_text_from_adf(self, adf_content) -> str:
        """Extract plain text from Atlassian Document Format.

        Preserves block-level structure (paragraphs, headings, list items)
        as separate lines so downstream code can split sections like
        "Description" and "Acceptance Criteria" reliably.
        """
        if not adf_content:
            return ''

        if isinstance(adf_content, str):
            return adf_content

        if not isinstance(adf_content, dict):
            return str(adf_content)

        BLOCK_TYPES = {'paragraph', 'heading', 'listItem', 'codeBlock', 'blockquote'}

        lines = []
        current_run = []

        def flush():
            if current_run:
                lines.append(''.join(current_run).strip())
                current_run.clear()

        def walk(node):
            if isinstance(node, dict):
                node_type = node.get('type')
                if node_type == 'text':
                    current_run.append(node.get('text', ''))
                elif node_type == 'hardBreak':
                    flush()
                elif 'content' in node:
                    for child in node['content']:
                        walk(child)
                    if node_type in BLOCK_TYPES:
                        flush()
            elif isinstance(node, list):
                for item in node:
                    walk(item)

        walk(adf_content)
        flush()
        return '\n'.join(line for line in lines if line)

    def _adf_to_markdown(self, adf_content) -> str:
        """Convert Atlassian Document Format (ADF) into Markdown that mirrors
        how Jira actually renders the field (paragraph spacing, bullet/number
        list markers, checklists, links, bold/italic/code, headings), so the
        UI can render it with `st.markdown` and it looks the same as Jira.
        """
        if not adf_content:
            return ''

        if isinstance(adf_content, str):
            return adf_content

        if not isinstance(adf_content, dict):
            return str(adf_content)

        def render_text(node):
            text = node.get('text', '')
            marks = node.get('marks', []) or []
            link_href = None
            for mark in marks:
                mtype = mark.get('type')
                if mtype == 'link':
                    link_href = (mark.get('attrs') or {}).get('href')
            for mark in marks:
                mtype = mark.get('type')
                if mtype == 'strong':
                    text = f'**{text}**'
                elif mtype == 'em':
                    text = f'*{text}*'
                elif mtype == 'code':
                    text = f'`{text}`'
                elif mtype == 'strike':
                    text = f'~~{text}~~'
            if link_href:
                text = f'[{text}]({link_href})'
            return text

        def render_inline(nodes):
            parts = []
            for node in nodes or []:
                ntype = node.get('type')
                if ntype == 'text':
                    parts.append(render_text(node))
                elif ntype == 'hardBreak':
                    parts.append('  \n')
                elif ntype == 'emoji':
                    parts.append((node.get('attrs') or {}).get('text', ''))
                elif ntype == 'mention':
                    parts.append('@' + (node.get('attrs') or {}).get('text', ''))
                elif ntype == 'inlineCard':
                    url = (node.get('attrs') or {}).get('url', '')
                    parts.append(f'[{url}]({url})' if url else '')
                elif 'content' in node:
                    parts.append(render_inline(node.get('content', [])))
            return ''.join(parts)

        def render_list(node, ordered, depth):
            lines = []
            for idx, item in enumerate(node.get('content', []) or [], 1):
                item_parts = []
                nested_lines = []
                for child in item.get('content', []) or []:
                    ctype = child.get('type')
                    if ctype == 'paragraph':
                        item_parts.append(render_inline(child.get('content', [])))
                    elif ctype in ('bulletList', 'orderedList'):
                        nested_lines.append(render_list(child, ctype == 'orderedList', depth + 1))
                    elif ctype == 'taskList':
                        nested_lines.append(render_task_list(child, depth + 1))
                    else:
                        item_parts.append(render_inline(child.get('content', [])))
                prefix = '  ' * depth + (f'{idx}. ' if ordered else '- ')
                text = ' '.join(p for p in item_parts if p)
                lines.append(f'{prefix}{text}')
                lines.extend(nested_lines)
            return '\n'.join(lines)

        def render_task_list(node, depth):
            """Render a Jira "checklist" (ADF taskList/taskItem nodes) as nested
            Markdown checkbox items ("- [ ] text" / "- [x] text")."""
            lines = []
            for item in node.get('content', []) or []:
                if item.get('type') != 'taskItem':
                    continue
                checked = (item.get('attrs') or {}).get('state') == 'DONE'
                inline_nodes = []
                nested_lines = []
                for child in item.get('content', []) or []:
                    ctype = child.get('type')
                    if ctype == 'taskList':
                        nested_lines.append(render_task_list(child, depth + 1))
                    elif ctype in ('bulletList', 'orderedList'):
                        nested_lines.append(render_list(child, ctype == 'orderedList', depth + 1))
                    else:
                        # taskItem content is a flat run of inline nodes
                        # (text, hardBreak, etc.), not wrapped in a paragraph.
                        inline_nodes.append(child)
                text = render_inline(inline_nodes)
                box = '[x]' if checked else '[ ]'
                prefix = '  ' * depth + f'- {box} '
                lines.append(f'{prefix}{text}')
                lines.extend(nested_lines)
            return '\n'.join(lines)

        def render_block(node):
            ntype = node.get('type')
            if ntype == 'paragraph':
                return render_inline(node.get('content', []))
            if ntype == 'heading':
                level = (node.get('attrs') or {}).get('level', 1)
                return ('#' * min(level, 6)) + ' ' + render_inline(node.get('content', []))
            if ntype in ('bulletList', 'orderedList'):
                return render_list(node, ntype == 'orderedList', 0)
            if ntype == 'taskList':
                return render_task_list(node, 0)
            if ntype == 'codeBlock':
                code_text = render_inline(node.get('content', []))
                return f'```\n{code_text}\n```'
            if ntype == 'blockquote':
                inner = '\n'.join(render_block(c) for c in node.get('content', []) or [])
                return '\n'.join(f'> {line}' for line in inner.split('\n'))
            if ntype == 'rule':
                return '---'
            if ntype == 'mediaGroup' or ntype == 'mediaSingle':
                return ''
            if 'content' in node:
                return '\n\n'.join(
                    b for b in (render_block(c) for c in node.get('content', [])) if b is not None
                )
            return ''

        blocks = []
        for node in adf_content.get('content', []) or []:
            block_text = render_block(node)
            blocks.append(block_text if block_text is not None else '')

        return '\n\n'.join(b for b in blocks if b != '')

    def _calculate_ai_similarity(self, current_story_content: str, candidate_stories: List[Dict], max_results: int) -> List[Dict]:
        """Calculate semantic similarity using Azure OpenAI embeddings"""
        try:
            from openai import AzureOpenAI
            import os
            import numpy as np

            print(f"[DEBUG] Initializing Azure OpenAI for embeddings...")

            # Initialize Azure OpenAI client
            client = AzureOpenAI(
                azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
                api_key=os.getenv("AZURE_OPENAI_API_KEY"),
                api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")
            )

            # Get embedding for current story
            print(f"[DEBUG] Getting embedding for current story...")
            current_embedding = client.embeddings.create(
                input=current_story_content,
                model="text-embedding-ada-002"  # Standard embedding model
            ).data[0].embedding

            # Calculate similarity for each candidate
            similar_stories = []

            for idx, issue in enumerate(candidate_stories):
                if idx % 10 == 0:
                    print(f"[DEBUG] Processing candidate {idx + 1}/{len(candidate_stories)}...")

                issue_fields = issue.get('fields', {})

                # Extract candidate story content
                candidate_title = issue_fields.get('summary', '')
                candidate_desc = self._extract_text_from_adf(issue_fields.get('description', ''))

                candidate_ac = ''
                for ac_field in ['customfield_10091', 'customfield_10092', 'customfield_10093']:
                    if ac_field in issue_fields and issue_fields[ac_field]:
                        candidate_ac = self._extract_text_from_adf(issue_fields[ac_field])
                        if candidate_ac:
                            break

                candidate_content = f"Title: {candidate_title}\n\nDescription: {candidate_desc}\n\nAcceptance Criteria: {candidate_ac}"

                # Skip if no meaningful content
                if len(candidate_content.strip()) < 20:
                    continue

                # Get embedding for candidate story
                candidate_embedding = client.embeddings.create(
                    input=candidate_content,
                    model="text-embedding-ada-002"
                ).data[0].embedding

                # Calculate cosine similarity
                similarity_score = np.dot(current_embedding, candidate_embedding) / (
                    np.linalg.norm(current_embedding) * np.linalg.norm(candidate_embedding)
                )

                similar_stories.append({
                    'story_key': issue.get('key'),
                    'title': candidate_title,
                    'description': candidate_desc[:200] + '...' if len(candidate_desc) > 200 else candidate_desc,
                    'status': issue_fields.get('status', {}).get('name', 'Unknown'),
                    'priority': issue_fields.get('priority', {}).get('name', 'Unknown'),
                    'labels': issue_fields.get('labels', []),
                    'components': [c.get('name') for c in issue_fields.get('components', [])],
                    'created': issue_fields.get('created', ''),
                    'updated': issue_fields.get('updated', ''),
                    'match_score': float(similarity_score),
                    'similarity_type': 'AI Semantic'
                })

            # Sort by similarity score and return top results
            similar_stories.sort(key=lambda x: x['match_score'], reverse=True)

            top_score = similar_stories[0]['match_score'] if similar_stories else 0
            print(f"[DEBUG] AI similarity calculation complete. Top score: {top_score:.3f}")

            return similar_stories[:max_results]

        except Exception as e:
            print(f"[WARNING] AI similarity failed: {str(e)}. Falling back to text similarity.")
            return self._calculate_text_similarity(current_story_content, candidate_stories, max_results)

    def _calculate_text_similarity(self, current_story_content: str, candidate_stories: List[Dict], max_results: int) -> List[Dict]:
        """Fallback: Calculate simple text-based similarity using keyword matching"""
        from collections import Counter
        import re

        print(f"[DEBUG] Using text-based similarity (fallback)...")

        # Extract keywords from current story
        current_words = re.findall(r'\b\w+\b', current_story_content.lower())
        current_words = [w for w in current_words if len(w) > 3]  # Filter short words
        current_counter = Counter(current_words)

        similar_stories = []

        for issue in candidate_stories:
            issue_fields = issue.get('fields', {})

            # Extract candidate story content
            candidate_title = issue_fields.get('summary', '')
            candidate_desc = self._extract_text_from_adf(issue_fields.get('description', ''))

            candidate_content = f"{candidate_title} {candidate_desc}"
            candidate_words = re.findall(r'\b\w+\b', candidate_content.lower())
            candidate_words = [w for w in candidate_words if len(w) > 3]
            candidate_counter = Counter(candidate_words)

            # Calculate Jaccard similarity
            common_words = set(current_counter.keys()) & set(candidate_counter.keys())
            all_words = set(current_counter.keys()) | set(candidate_counter.keys())

            similarity_score = len(common_words) / len(all_words) if all_words else 0

            similar_stories.append({
                'story_key': issue.get('key'),
                'title': candidate_title,
                'description': candidate_desc[:200] + '...' if len(candidate_desc) > 200 else candidate_desc,
                'status': issue_fields.get('status', {}).get('name', 'Unknown'),
                'priority': issue_fields.get('priority', {}).get('name', 'Unknown'),
                'labels': issue_fields.get('labels', []),
                'components': [c.get('name') for c in issue_fields.get('components', [])],
                'created': issue_fields.get('created', ''),
                'updated': issue_fields.get('updated', ''),
                'match_score': similarity_score,
                'similarity_type': 'Text Matching'
            })

        # Sort by similarity score and return top results
        similar_stories.sort(key=lambda x: x['match_score'], reverse=True)

        return similar_stories[:max_results]

    def _calculate_match_score(self, original_fields: Dict, candidate_fields: Dict) -> float:
        """
        Calculate a match score between original story and candidate

        Args:
            original_fields: Original story fields from Jira API
            candidate_fields: Candidate story fields from Jira API

        Returns:
            Match score (0-1)
        """
        score = 0.0
        total_weight = 0.0

        # Label matching (weight: 0.5)
        original_labels = set(original_fields.get('labels', []))
        candidate_labels = set(candidate_fields.get('labels', []))
        if original_labels or candidate_labels:
            label_overlap = len(original_labels & candidate_labels)
            label_total = len(original_labels | candidate_labels)
            if label_total > 0:
                score += (label_overlap / label_total) * 0.5
            total_weight += 0.5

        # Component matching (weight: 0.3)
        original_comps = set([c.get('name') for c in original_fields.get('components', [])])
        candidate_comps = set([c.get('name') for c in candidate_fields.get('components', [])])
        if original_comps or candidate_comps:
            comp_overlap = len(original_comps & candidate_comps)
            comp_total = len(original_comps | candidate_comps)
            if comp_total > 0:
                score += (comp_overlap / comp_total) * 0.3
            total_weight += 0.3

        # Same priority (weight: 0.2)
        original_priority = original_fields.get('priority', {}).get('name') if original_fields.get('priority') else None
        candidate_priority = candidate_fields.get('priority', {}).get('name') if candidate_fields.get('priority') else None
        if original_priority and candidate_priority and original_priority == candidate_priority:
            score += 0.2
        total_weight += 0.2

        # Normalize score
        if total_weight > 0:
            return score / total_weight
        return 0.0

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

    def get_epics_for_project(self, project_key: str, max_results: int = 100) -> List[Dict]:
        """
        Get all Epics for a given project (fetches every page, no count cap).

        Args:
            project_key: Jira project key (e.g. 'AGRDIG')
            max_results: Page size per request (Jira Cloud hard limit is 100)

        Returns:
            List of epic issues (raw Jira issue dicts)
        """
        try:
            jql = f'project = {project_key} AND issuetype = Epic ORDER BY created DESC'
            all_epics = []
            next_page_token = None

            while True:
                result = self.search_issues(
                    jql=jql,
                    max_results=max_results,
                    fields=['summary', 'description', 'status'],
                    nextPageToken=next_page_token
                )
                issues = result.get('issues', [])
                if not issues:
                    break
                all_epics.extend(issues)

                next_page_token = result.get('nextPageToken')
                if not next_page_token:
                    break

            return all_epics
        except Exception as e:
            print(f"Error fetching epics for project {project_key}: {e}")
            return []

    def _count_stories_for_epic_chunk(self, epic_keys_chunk: List[str], max_results: int = 100) -> Dict[str, int]:
        """Fetch story counts for a chunk of epics using a single batched
        JQL query (`parent in (...)`), paginating as needed. Counts how many
        returned stories belong to each parent/epic key.

        This is the unit of work handed to each worker thread by
        get_story_counts_for_epics, so multiple chunks can be fetched from
        Jira concurrently instead of one-request-per-epic sequentially.
        """
        counts = {key: 0 for key in epic_keys_chunk}
        if not epic_keys_chunk:
            return counts
        keys_list = ", ".join(epic_keys_chunk)
        # Only count Story/Bug child issues - excludes Task, Sub-task, Test,
        # Sub Execution, etc. from the epic's displayed story count.
        jql = f'parent in ({keys_list}) AND issuetype in (Story, Bug)'
        next_page_token = None
        try:
            while True:
                result = self.search_issues(
                    jql=jql,
                    max_results=max_results,
                    fields=['parent'],
                    nextPageToken=next_page_token
                )
                issues = result.get('issues', []) if result else []
                if not issues:
                    break
                for issue in issues:
                    parent_key = (issue.get('fields', {}) or {}).get('parent', {}).get('key')
                    if parent_key in counts:
                        counts[parent_key] += 1
                next_page_token = result.get('nextPageToken')
                if not next_page_token:
                    break
        except Exception as e:
            print(f"Error batch-counting stories for epics {epic_keys_chunk}: {e}")
        return counts

    def get_story_counts_for_epics(self, project_key: str, epic_keys: List[str],
                                    chunk_size: int = 50, max_workers: int = 5) -> Dict[str, int]:
        """Get the story count for many epics at once.

        Instead of issuing one Jira request per epic (N+1 calls, the main
        cause of slow "select project -> retrieve epics" loads for projects
        with many epics), this batches epic keys into JQL `parent in (...)`
        queries (a handful of calls instead of N) and, when there's more
        than one chunk, fetches those chunks concurrently via a thread pool
        since each chunk is an independent network request with no
        dependency on the others.

        Args:
            project_key: Jira project key (used only for logging context)
            epic_keys: List of epic keys to get story counts for
            chunk_size: Max epics per JQL `in (...)` clause
            max_workers: Max concurrent chunk requests

        Returns:
            Dict mapping epic_key -> story_count (0 for epics with no stories)
        """
        counts: Dict[str, int] = {key: 0 for key in epic_keys}
        if not epic_keys:
            return counts

        chunks = [epic_keys[i:i + chunk_size] for i in range(0, len(epic_keys), chunk_size)]

        if len(chunks) == 1:
            counts.update(self._count_stories_for_epic_chunk(chunks[0]))
            return counts

        with ThreadPoolExecutor(max_workers=min(max_workers, len(chunks))) as executor:
            future_to_chunk = {
                executor.submit(self._count_stories_for_epic_chunk, chunk): chunk
                for chunk in chunks
            }
            for future in as_completed(future_to_chunk):
                try:
                    counts.update(future.result())
                except Exception as e:
                    print(f"Error in parallel story-count chunk for project {project_key}: {e}")

        return counts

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
                    next_page_token = None

                    while True:
                        result = self.search_issues(
                            jql=jql,
                            max_results=max_results,
                            fields=['*all'],  # Request all fields
                            nextPageToken=next_page_token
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

                        # Check if there are more pages
                        next_page_token = result.get('nextPageToken')
                        if not next_page_token:
                            break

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
                self.link_issue(response['key'], story_key, link_type="Test")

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
                self.link_issue(response['key'], story_key, link_type="Test")

            return response

        except Exception as e:
            raise Exception(f"Failed to create test execution: {str(e)}")

    def create_sub_test_execution(self, project_key: str, story_key: str,
                                 summary: str) -> Dict:
        """
        Create a "Sub Test Execution" issue as a subtask of the given story.

        Args:
            project_key: Project key (e.g., 'AGRDIG')
            story_key: Parent story key this sub-task belongs to
            summary: Sub Test Execution title (e.g. "QA - <story title>")

        Returns:
            Created issue data
        """
        endpoint = "/rest/api/3/issue"

        payload = {
            "fields": {
                "project": {
                    "key": project_key
                },
                "parent": {
                    "key": story_key
                },
                "summary": summary,
                "issuetype": {
                    "name": "Sub Test Execution"
                }
            }
        }

        try:
            return self._make_request("POST", endpoint, data=payload)
        except Exception as e:
            raise Exception(f"Failed to create Sub Test Execution: {str(e)}")

    def get_sub_test_execution_key(self, story_key: str) -> Optional[str]:
        """
        Find the "Sub Test Execution" subtask already linked to a story, if any
        (created by a previous push from this tool).

        Args:
            story_key: Story key to look under

        Returns:
            The sub test execution's issue key, or None if the story has no
            such subtask (or lookup fails).
        """
        try:
            issue = self.get_issue(story_key, fields=['subtasks'])
            subtasks = issue.get('fields', {}).get('subtasks', []) or []
            for subtask in subtasks:
                issuetype_name = (subtask.get('fields', {}).get('issuetype', {}) or {}).get('name', '')
                if issuetype_name == 'Sub Test Execution':
                    return subtask.get('key')
            return None
        except Exception as e:
            print(f"Warning: Failed to look up Sub Test Execution for {story_key}: {str(e)}")
            return None

    def link_issue(self, issue_key: str, linked_issue_key: str,
                  link_type: str = "Test") -> bool:
        """
        Create a link between two issues

        Args:
            issue_key: Source issue key
            linked_issue_key: Target issue key to link to
            link_type: Link type name (default: "Test", the Xray-provided link type with inward "is tested by" / outward "tests")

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

    def update_issue_summary(self, issue_key: str, summary: str) -> bool:
        """
        Update the summary (title) of an existing issue

        Args:
            issue_key: Issue key to update (e.g., 'AGRDIG-4083')
            summary: New summary text

        Returns:
            True if successful
        """
        endpoint = f"/rest/api/3/issue/{issue_key}"
        payload = {
            "fields": {
                "summary": summary
            }
        }

        try:
            self._make_request("PUT", endpoint, data=payload)
            return True
        except Exception as e:
            raise Exception(f"Failed to update issue {issue_key}: {str(e)}")

    def get_issue_links(self, issue_key: str) -> List[Dict]:
        """
        Get all issue links for an issue

        Args:
            issue_key: Issue key (e.g., 'AGRDIG-123')

        Returns:
            List of dicts: {'link_id': str, 'linked_key': str, 'type_name': str}
        """
        issue = self.get_issue(issue_key, fields=['issuelinks'])
        issue_links = issue.get('fields', {}).get('issuelinks', [])

        results = []
        for link in issue_links:
            linked_issue = link.get('inwardIssue') or link.get('outwardIssue')
            if not linked_issue:
                continue
            results.append({
                'link_id': link.get('id'),
                'linked_key': linked_issue.get('key'),
                'type_name': link.get('type', {}).get('name', '')
            })
        return results

    def delete_issue_link(self, link_id: str) -> bool:
        """
        Delete an issue link by its link id

        Args:
            link_id: The issue link id (as returned by get_issue_links)

        Returns:
            True if successful
        """
        endpoint = f"/rest/api/3/issueLink/{link_id}"
        try:
            self._make_request("DELETE", endpoint)
            return True
        except Exception as e:
            print(f"Warning: Failed to delete issue link {link_id}: {str(e)}")
            return False

    def unlink_issue(self, issue_key: str, linked_issue_key: str,
                    link_type: str = "Test") -> bool:
        """
        Remove the link between two issues

        Args:
            issue_key: One side of the link
            linked_issue_key: Other side of the link
            link_type: Link type name to match (default: "Test")

        Returns:
            True if a matching link was found and removed, False otherwise
        """
        links = self.get_issue_links(issue_key)
        for link in links:
            if link['linked_key'] == linked_issue_key and link['type_name'] == link_type:
                return self.delete_issue_link(link['link_id'])
        print(f"Warning: No '{link_type}' link found between {issue_key} and {linked_issue_key}")
        return False
