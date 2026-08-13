"""
AI Test Case Generator using Azure OpenAI and ChromaDB
"""
import os
import json
from typing import List, Dict, Optional
from openai import AzureOpenAI
from dotenv import load_dotenv

load_dotenv()


class AITestGenerator:
    """Generate test cases using Azure OpenAI based on similar stories from ChromaDB"""
    
    def __init__(self):
        """Initialize Azure OpenAI client"""
        try:
            self.client = AzureOpenAI(
                azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
                api_key=os.getenv("AZURE_OPENAI_API_KEY"),
                api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
                timeout=60.0,
                max_retries=2
            )
            self.deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-4")
        except Exception as e:
            print(f"Error initializing Azure OpenAI client: {e}")
            raise
        
    def generate_test_cases(self, 
                          new_story: Dict,
                          similar_stories: List[Dict],
                          similar_test_cases: List[Dict],
                          num_test_cases: int = 5) -> Dict:
        """
        Generate test cases for a new story based on similar stories
        
        Args:
            new_story: Dictionary with story details (key, title, description, acceptance_criteria)
            similar_stories: List of similar stories from ChromaDB
            similar_test_cases: List of test cases from similar stories
            num_test_cases: Number of test cases to generate (default: 5)
            
        Returns:
            Dictionary with generated test cases in standard format
        """
        # Build the prompt
        system_prompt = self._build_system_prompt()
        user_prompt = self._build_user_prompt(new_story, similar_stories, similar_test_cases, num_test_cases)
        
        # Call Azure OpenAI
        try:
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                max_completion_tokens=4000,
                response_format={"type": "json_object"}
            )
            
            # Parse response
            content = response.choices[0].message.content
            result = json.loads(content)
            
            return {
                'success': True,
                'test_cases': result.get('test_cases', []),
                'model': self.deployment,
                'total_tokens': response.usage.total_tokens
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'test_cases': []
            }
    
    def _build_system_prompt(self) -> str:
        """Build the system prompt for the AI"""
        return """You are an expert QA Engineer with 10+ years of experience in test case design for web applications.

Your task is to generate comprehensive, high-quality test cases based on user stories and acceptance criteria.

Guidelines:
1. Generate clear, executable test cases
2. Cover positive scenarios, negative scenarios, and edge cases
3. Each test case should have:
   - A descriptive name/title
   - Multiple detailed steps with:
     * Action: What to do
     * Data: Input data or parameters (can be empty)
     * Expected Result: What should happen
4. Base your test cases on the similar stories provided, but adapt them to the new story
5. Ensure test steps are specific, measurable, and testable
6. Consider user experience, security, and performance aspects
7. Follow industry best practices for test case design

Output Format:
Return a JSON object with a "test_cases" array. Each test case should have:
{
  "test_cases": [
    {
      "title": "Test case title",
      "steps": [
        {
          "Step": 1,
          "Action": "Action description",
          "Data": "Input data or empty string",
          "Expected Result": "Expected outcome"
        }
      ]
    }
  ]
}"""

    def _build_user_prompt(self, 
                          new_story: Dict,
                          similar_stories: List[Dict],
                          similar_test_cases: List[Dict],
                          num_test_cases: int) -> str:
        """Build the user prompt with story details and examples"""
        
        prompt = f"""Generate {num_test_cases} comprehensive test cases for the following new story:

NEW STORY:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Story ID: {new_story.get('story_key', 'N/A')}
Title: {new_story.get('title', 'N/A')}

Description:
{new_story.get('description', 'N/A')}

Acceptance Criteria:
{new_story.get('acceptance_criteria', 'N/A')}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

"""
        
        # Add similar stories as examples
        if similar_stories and similar_test_cases:
            prompt += "\nSIMILAR STORIES (for reference):\n"
            prompt += "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            
            for idx, story in enumerate(similar_stories[:3], 1):  # Limit to top 3 similar stories
                story_key = story.get('story_key', 'N/A')
                prompt += f"\n📋 Similar Story {idx}:\n"
                prompt += f"ID: {story_key}\n"
                prompt += f"Title: {story.get('title', 'N/A')}\n"
                prompt += f"Description: {story.get('description', 'N/A')[:200]}...\n\n"
                
                # Find test cases for this story
                story_tests = [tc for tc in similar_test_cases if tc.get('story_key') == story_key]
                
                if story_tests:
                    prompt += f"Test Cases for this story:\n\n"
                    for tc_idx, tc in enumerate(story_tests[:2], 1):  # Limit to 2 test cases per story
                        prompt += f"  Test Case {tc_idx}: {tc.get('summary', 'N/A')}\n"
                        
                        # Get steps
                        steps = tc.get('steps', [])
                        if steps:
                            for step in steps[:3]:  # Show first 3 steps
                                prompt += f"    Step {step.get('Step', 0)}: {step.get('Action', 'N/A')}\n"
                                if step.get('Data'):
                                    prompt += f"      Data: {step.get('Data', '')}\n"
                                prompt += f"      Expected: {step.get('Expected Result', 'N/A')}\n"
                        prompt += "\n"
                
                prompt += "─" * 80 + "\n"
        
        prompt += """

Now, generate test cases for the NEW STORY above. 

Requirements:
- Generate exactly """ + str(num_test_cases) + """ test cases
- Cover different scenarios (positive, negative, edge cases)
- Each test case should have 3-7 detailed steps
- Use the similar stories as inspiration but adapt to the new story's specific requirements
- Ensure all acceptance criteria are covered
- Make steps clear, specific, and executable

Return the test cases in JSON format as specified in the system prompt.
"""
        
        return prompt


if __name__ == "__main__":
    # Test the generator
    generator = AITestGenerator()
    
    # Test story
    test_story = {
        'story_key': 'AGRDIG-3500',
        'title': 'User Login Functionality',
        'description': 'As a user, I want to login to the system so that I can access my account',
        'acceptance_criteria': '• User can enter username and password\n• System validates credentials\n• User is redirected to dashboard on success\n• Error message shown for invalid credentials'
    }
    
    # Mock similar stories
    similar_stories = [{
        'story_key': 'AGRDIG-3400',
        'title': 'User Authentication',
        'description': 'Authentication system for users'
    }]
    
    # Mock test cases
    similar_test_cases = [{
        'story_key': 'AGRDIG-3400',
        'summary': 'Verify valid login',
        'steps': [
            {'Step': 1, 'Action': 'Navigate to login page', 'Data': '', 'Expected Result': 'Login page displays'},
            {'Step': 2, 'Action': 'Enter credentials', 'Data': 'user@example.com / password123', 'Expected Result': 'Credentials accepted'}
        ]
    }]
    
    print("Testing AI Test Generator...")
    result = generator.generate_test_cases(test_story, similar_stories, similar_test_cases)
    
    if result['success']:
        print(f"✅ Generated {len(result['test_cases'])} test cases")
        print(f"Tokens used: {result['total_tokens']}")
    else:
        print(f"❌ Error: {result['error']}")
