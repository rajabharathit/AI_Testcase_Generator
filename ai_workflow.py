"""
Complete AI Test Case Generation Workflow

Steps:
1. Fetch story from Jira
2. Store story in ChromaDB
3. Find similar stories using vector search
4. Retrieve test cases for similar stories
5. Generate new test cases using AI
6. Return for user approval
7. Store approved test cases in ChromaDB
"""
from typing import Dict, List, Optional
from jira_service import JiraService
from chroma_storage import ChromaTestCaseStorage
from ai_test_generator import AITestGenerator


class AITestGenerationWorkflow:
    """Complete workflow for AI-powered test case generation"""
    
    def __init__(self):
        """Initialize all required services"""
        self.jira_service = JiraService()
        self.chroma_storage = ChromaTestCaseStorage()
        self.ai_generator = AITestGenerator()
    
    def get_clarifying_questions(self, story: Dict, similar_stories: Optional[List[Dict]] = None) -> Dict:
        """
        Ask the AI if it needs more information about the story before generating
        test cases. Thin wrapper around AITestGenerator.generate_clarifying_questions.

        Args:
            story: Story details dict (story_key, title, description, acceptance_criteria)
            similar_stories: Optional similar stories for extra context

        Returns:
            Dictionary with 'success', 'needs_clarification', 'questions', 'reasoning'
        """
        return self.ai_generator.generate_clarifying_questions(story, similar_stories)

    def get_next_clarifying_question(self, story: Dict, similar_stories: Optional[List[Dict]] = None,
                                      qa_history: Optional[List[Dict]] = None,
                                      max_questions: int = 3) -> Dict:
        """
        Thin wrapper around AITestGenerator.generate_next_clarifying_question, used to
        ask one clarifying question at a time and decide dynamically whether another
        is needed based on the answers given so far, capped at max_questions total.

        Args:
            story: Story details dict (story_key, title, description, acceptance_criteria)
            similar_stories: Optional similar stories for extra context
            qa_history: Optional list of {'question': str, 'answer': str} already asked/answered
            max_questions: Hard cap on total questions asked for this story (default: 3)

        Returns:
            Dictionary with 'success', 'needs_more', 'question', 'reasoning'
        """
        return self.ai_generator.generate_next_clarifying_question(story, similar_stories, qa_history, max_questions)

    def generate_tests_for_story(self,
                                 story_id: str,
                                 num_similar_stories: int = 5,
                                 num_test_cases: int = 5,
                                 clarifications: Optional[Dict[str, str]] = None,
                                 project_key: Optional[str] = None) -> Dict:
        """
        Complete workflow to generate test cases for a story

        Args:
            story_id: Jira story ID (e.g., 'AGRDIG-3500')
            num_similar_stories: Number of similar stories to retrieve (default: 5)
            num_test_cases: Number of test cases to generate (default: 5)
            clarifications: Optional dict mapping clarifying question -> user's answer,
                             collected interactively before generation
            project_key: Optional project name/key. When provided, the story is tagged
                         under this project, and similar-story search is restricted to
                         stories already tagged under this project.

        Returns:
            Dictionary with:
                - story: Story details
                - similar_stories: List of similar stories found
                - generated_tests: AI-generated test cases
                - success: Boolean indicating success/failure
                - error: Error message if failed
        """
        result = {
            'success': False,
            'story': None,
            'similar_stories': [],
            'generated_tests': [],
            'error': None,
            'workflow_steps': []
        }
        
        try:
            # Step 1: Fetch story from Jira
            print(f"\n{'='*80}")
            print(f" AI Test Case Generation Workflow")
            print(f"{'='*80}\n")
            
            print(" Step 1: Fetching story from Jira...")
            story_data = self.jira_service.get_issue(story_id)
            
            if not story_data:
                result['error'] = f"Story {story_id} not found in Jira"
                return result
            
            fields = story_data.get('fields', {})
            
            # Extract story details
            story = {
                'story_key': story_id,
                'title': fields.get('summary', ''),
                'description': self._extract_description(fields),
                'acceptance_criteria': self._extract_acceptance_criteria(fields),
                'status': fields.get('status', {}).get('name', ''),
                'priority': fields.get('priority', {}).get('name', '')
            }
            
            result['story'] = story
            result['workflow_steps'].append({
                'step': 1,
                'name': 'Fetch Story',
                'status': 'success',
                'details': f"Fetched story: {story['title']}"
            })
            print(f" Story fetched: {story['title']}\n")
            
            # Step 2: Store story in ChromaDB
            print(" Step 2: Storing story in ChromaDB...")
            store_kwargs = {}
            if project_key:
                store_kwargs['project_key'] = project_key
            self.chroma_storage.store_story(
                story_key=story['story_key'],
                summary=story['title'],
                description=f"Description:\n{story['description']}\n\nAcceptance Criteria:\n{story['acceptance_criteria']}",
                test_case_count=0,
                update_existing=True,
                **store_kwargs
            )
            result['workflow_steps'].append({
                'step': 2,
                'name': 'Store Story',
                'status': 'success',
                'details': 'Story stored in ChromaDB'
            })
            print(f" Story stored in ChromaDB\n")

            # Step 3: Find similar stories using vector search
            print(f" Step 3: Finding {num_similar_stories} similar stories...")
            search_query = f"{story['title']} {story['description']}"
            similar_stories = self.chroma_storage.search_similar_stories(
                search_query,
                n_results=num_similar_stories,
                project_key=project_key
            )
            
            result['similar_stories'] = similar_stories
            result['workflow_steps'].append({
                'step': 3,
                'name': 'Find Similar Stories',
                'status': 'success',
                'details': f"Found {len(similar_stories)} similar stories"
            })
            print(f" Found {len(similar_stories)} similar stories\n")
            
            if similar_stories:
                for idx, sim_story in enumerate(similar_stories[:3], 1):
                    similarity_score = sim_story.get('similarity_score', 0) * 100
                    print(f" {idx}. {sim_story.get('story_key')}: {sim_story.get('title', 'N/A')[:60]}... (Similarity: {similarity_score:.1f}%)")
                print()
            
            # Step 4: Retrieve test cases from similar stories
            print(" Step 4: Retrieving test cases from similar stories...")
            similar_test_cases = []
            stories_with_tests = []

            for sim_story in similar_stories:
                test_cases = self.chroma_storage.get_test_cases_by_story(sim_story['story_key'])
                if test_cases:
                    similar_test_cases.extend(test_cases)
                    stories_with_tests.append(sim_story['story_key'])

            # Check if we have any test cases for reference from similar stories
            if len(similar_test_cases) == 0:
                result['error'] = "No test cases found for similar stories in database. The similar stories don't have test cases to use as reference format. Please import stories with test cases first or use 'Generate from Scratch' option."
                result['workflow_steps'].append({
                    'step': 4,
                    'name': 'Retrieve Test Cases from Similar Stories',
                    'status': 'failed',
                    'details': f'Found {len(similar_stories)} similar stories, but none have test cases'
                })
                print(f" Similar stories found, but no test cases available\n")
                print(f" Tip: The similar stories need to have test cases as reference format\n")
                print(f" Import stories with test cases first, or use 'Generate from Scratch' option\n")
                return result

            result['workflow_steps'].append({
                'step': 4,
                'name': 'Retrieve Test Cases from Similar Stories',
                'status': 'success',
                'details': f"Retrieved {len(similar_test_cases)} test cases from {len(stories_with_tests)} similar stories"
            })
            print(f" Retrieved {len(similar_test_cases)} test cases from {len(stories_with_tests)} similar stories\n")

            # Show which similar stories had test cases
            if stories_with_tests:
                print(f" Stories with test cases:")
                for story_key in stories_with_tests[:3]:
                    print(f" - {story_key}")
                if len(stories_with_tests) > 3:
                    print(f"... and {len(stories_with_tests) - 3} more")
                print()
            
            # Step 5: Generate test cases using AI
            print(f" Step 5: Generating {num_test_cases} test cases using AI...")
            print(f" Model: {self.ai_generator.deployment}")
            print(f" Provider: Azure OpenAI\n")
            
            ai_result = self.ai_generator.generate_test_cases(
                new_story=story,
                similar_stories=similar_stories,
                similar_test_cases=similar_test_cases,
                num_test_cases=num_test_cases,
                clarifications=clarifications
            )
            
            if not ai_result['success']:
                result['error'] = f"AI generation failed: {ai_result.get('error')}"
                result['workflow_steps'].append({
                    'step': 5,
                    'name': 'Generate Test Cases',
                    'status': 'failed',
                    'details': result['error']
                })
                return result
            
            # Format generated test cases
            generated_tests = []
            for idx, test_case in enumerate(ai_result['test_cases'], 1):
                generated_tests.append({
                    'key': f"{story_id}_AI_TC{idx:03d}",
                    'title': test_case.get('title', f'Test Case {idx}'),
                    'steps': test_case.get('steps', []),
                    'generated_by': 'AI',
                    'approved': False
                })
            
            result['generated_tests'] = generated_tests
            result['ai_model'] = ai_result.get('model')
            result['tokens_used'] = ai_result.get('total_tokens')
            result['workflow_steps'].append({
                'step': 5,
                'name': 'Generate Test Cases',
                'status': 'success',
                'details': f"Generated {len(generated_tests)} test cases using {ai_result.get('total_tokens')} tokens"
            })
            
            print(f" Generated {len(generated_tests)} test cases")
            print(f" Tokens used: {ai_result.get('total_tokens')}\n")
            
            result['success'] = True
            
            print(f"{'='*80}")
            print(f" Workflow Complete!")
            print(f"{'='*80}\n")
            
            return result
            
        except Exception as e:
            result['error'] = str(e)
            result['workflow_steps'].append({
                'step': 'error',
                'name': 'Workflow Error',
                'status': 'failed',
                'details': str(e)
            })
            print(f"\n Error: {e}\n")
            return result
    
    def store_approved_tests(self, story_key: str, approved_tests: List[Dict]) -> Dict:
        """
        Store approved AI-generated test cases in ChromaDB
        
        Args:
            story_key: Story ID
            approved_tests: List of approved test cases
            
        Returns:
            Dictionary with storage statistics
        """
        print(f"\n{'='*80}")
        print(f" Storing Approved Test Cases")
        print(f"{'='*80}\n")
        
        result = self.chroma_storage.store_complete_story_with_tests(
            story_key=story_key,
            story_summary="", # Story already exists
            story_description="",
            test_cases_list=approved_tests,
            update_existing=True
        )
        
        print(f"\n Stored {result.get('test_cases_added', 0)} test cases")
        print(f" Total steps: {result.get('total_steps', 0)}\n")
        
        return result
    
    def _extract_description(self, fields: Dict) -> str:
        """Extract description from Jira fields"""
        from app import parse_adf_to_text
        
        description = fields.get('description', '')
        if isinstance(description, dict):
            description = parse_adf_to_text(description)
        
        return description
    
    def _extract_acceptance_criteria(self, fields: Dict) -> str:
        """Extract acceptance criteria from Jira fields"""
        from app import parse_adf_to_text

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
                            return parsed
                    elif isinstance(value, str) and len(value.strip()) > 5:
                        return value

        # Method 2: Look for ADF fields with bullet lists or task lists (checkboxes)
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
                        # Look for bullet lists OR task lists (checkboxes)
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


if __name__ == "__main__":
    # Test the workflow
    workflow = AITestGenerationWorkflow()
    
    # Test with a story ID
    result = workflow.generate_tests_for_story(
        story_id="AGRDIG-2953",
        num_similar_stories=5,
        num_test_cases=3
    )
    
    if result['success']:
        print("\n Generated Test Cases:")
        for test in result['generated_tests']:
            print(f"\n • {test['title']}")
            print(f" Steps: {len(test['steps'])}")
    else:
        print(f"\n Failed: {result['error']}")
