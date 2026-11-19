"""
AI Test Case Generator using Azure OpenAI and ChromaDB
"""
import os
import re
import json
from typing import List, Dict, Optional
from openai import AzureOpenAI
from dotenv import load_dotenv

load_dotenv()

# When a feature has more than this many stories, full-context mode switches
# to the hybrid strategy (lightweight titles for every story + full detail
# for only the top-K most similar ones) to avoid oversized prompts/truncation.
HYBRID_STORY_THRESHOLD = 12
# Number of most-similar stories that get full detail (description, AC,
# test cases, steps) in hybrid mode.
HYBRID_TOP_K = 5

_WORD_RE = re.compile(r"[a-zA-Z0-9]+")


def _tokenize(text: str) -> set:
    """Lowercase word-set tokenizer used for simple keyword-overlap similarity."""
    if not text:
        return set()
    return set(_WORD_RE.findall(text.lower()))


def _story_similarity(new_story: Dict, other_story: Dict) -> float:
    """Lightweight similarity score (Jaccard overlap on title+description words)
    between the new story and a candidate story. No embeddings/AI calls needed -
    just enough signal to rank which stories are most relevant for full detail."""
    new_tokens = _tokenize(new_story.get('title', '')) | _tokenize(new_story.get('description', ''))
    other_tokens = _tokenize(other_story.get('title', '')) | _tokenize(other_story.get('description', ''))
    if not new_tokens or not other_tokens:
        return 0.0
    intersection = len(new_tokens & other_tokens)
    union = len(new_tokens | other_tokens)
    return intersection / union if union else 0.0


class AITestGenerator:
    """Generate test cases using Azure OpenAI based on similar stories from ChromaDB"""
    
    def __init__(self):
        """Initialize Azure OpenAI client"""
        try:
            self.client = AzureOpenAI(
                azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
                api_key=os.getenv("AZURE_OPENAI_API_KEY") or os.getenv("AZURE_OPENAI_KEY"),
                api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
                timeout=60.0,
                max_retries=2
            )
            self.deployment = (
                os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME")
                or os.getenv("AZURE_OPENAI_DEPLOYMENT")
                or "gpt-4"
            )
        except Exception as e:
            print(f"Error initializing Azure OpenAI client: {e}")
            raise
        
    def generate_clarifying_questions(self,
                                     new_story: Dict,
                                     similar_stories: Optional[List[Dict]] = None,
                                     max_questions: int = 5) -> Dict:
        """
        Ask the AI to review the story and decide whether it needs more
        information from the user before it can write good test cases.

        Always checks for platform/device scope ambiguity (Web, Mobile App,
        Kiosk, Tablet, etc.) in addition to other ambiguities.

        Args:
            new_story: Dictionary with story details (story_key, title, description, acceptance_criteria)
            similar_stories: Optional list of similar stories for extra context
            max_questions: Maximum number of clarifying questions to ask (default: 5)

        Returns:
            Dictionary:
            {
                'success': bool,
                'needs_clarification': bool,
                'questions': List[{'question': str, 'options': List[str]}],
                'reasoning': str,
                'error': str (only if success is False)
            }
        """
        system_prompt = f"""You are an expert QA Engineer preparing to write test cases for a user story.

Before writing test cases, review the story below and decide if you are genuinely missing
information that would materially change the test cases you write (for example:
unclear acceptance criteria, missing input validation rules, unspecified error
messages, ambiguous user roles/permissions, unclear data formats, missing edge-case
behavior, unclear platform/device scope, etc.)

Only ask a question if the ambiguity would actually change what you write and you
cannot reasonably infer the answer from the story, its description, acceptance
criteria, or the similar stories provided. If the story is already clear enough to
write solid test cases, set "needs_clarification" to false and return an empty
questions list - do not invent questions just to have something to ask, and do not
ask about platform/device scope unless the story is genuinely ambiguous about it.

If (and only if) you do have genuine doubts, ask at most {max_questions} questions.
Keep each question SHORT and CLEAR:
- One single sentence, under 20 words.
- Plain, simple language - no jargon, no parenthetical examples, no sub-clauses.
- Ask about exactly ONE thing per question. If you have multiple doubts, split them
  into separate questions instead of combining them with "and"/commas.
- A busy reader should be able to read and answer it in a few seconds.

For each question, if there are reasonable discrete choices the user could pick from
(for example platforms, user roles, yes/no, specific formats), include them as a short
"options" list so the user can pick one quickly instead of typing. If a question is
open-ended and has no sensible fixed choices, leave "options" as an empty list.

Return ONLY a JSON object in this exact format:
{{
  "needs_clarification": true or false,
  "reasoning": "brief explanation of why questions are (or are not) needed",
  "questions": [
    {{"question": "question text", "options": ["option 1", "option 2", ...]}},
    ...
  ]
}}"""

        similar_context = ""
        if similar_stories:
            similar_context = "\n\nSIMILAR STORIES (for context only):\n"
            for story in similar_stories[:3]:
                similar_context += f"- {story.get('story_key', 'N/A')}: {story.get('title', 'N/A')}\n"

        user_prompt = f"""STORY TO REVIEW:
Story ID: {new_story.get('story_key', 'N/A')}
Title: {new_story.get('title', 'N/A')}

Description:
{new_story.get('description', 'N/A')}

Acceptance Criteria:
{new_story.get('acceptance_criteria', 'N/A')}
{similar_context}
"""

        try:
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                max_completion_tokens=800,
                response_format={"type": "json_object"}
            )

            content = response.choices[0].message.content
            result = json.loads(content)

            raw_questions = result.get('questions', []) or []
            questions = []
            for q in raw_questions:
                if isinstance(q, str) and q.strip():
                    questions.append({'question': q.strip(), 'options': []})
                elif isinstance(q, dict) and isinstance(q.get('question'), str) and q.get('question').strip():
                    options = q.get('options', []) or []
                    options = [o for o in options if isinstance(o, str) and o.strip()]
                    questions.append({'question': q['question'].strip(), 'options': options})
            questions = questions[:max_questions]

            return {
                'success': True,
                'needs_clarification': bool(result.get('needs_clarification', False)) and len(questions) > 0,
                'questions': questions,
                'reasoning': result.get('reasoning', '')
            }

        except Exception as e:
            return {
                'success': False,
                'needs_clarification': False,
                'questions': [],
                'reasoning': '',
                'error': str(e)
            }

    def generate_next_clarifying_question(self,
                                         new_story: Dict,
                                         similar_stories: Optional[List[Dict]] = None,
                                         qa_history: Optional[List[Dict]] = None,
                                         max_questions: int = 3) -> Dict:
        """
        Ask the AI, one question at a time, whether it still needs more information
        before it can write good test cases for this story. The AI sees everything
        asked and answered so far and decides dynamically whether another question
        is needed, but is capped at a small number of the most important questions.

        Args:
            new_story: Dictionary with story details (story_key, title, description, acceptance_criteria)
            similar_stories: Optional list of similar stories for extra context
            qa_history: Optional list of {'question': str, 'answer': str} already asked/answered
                        in this session, used so the AI doesn't repeat itself and can decide
                        if it is now satisfied or still needs clarification.
            max_questions: Hard cap on how many questions can be asked in this session
                        (default: 3). Once this many have been asked, no more are requested.

        Returns:
            Dictionary:
            {
                'success': bool,
                'needs_more': bool,
                'question': {'question': str, 'options': List[str]} or None,
                'reasoning': str,
                'error': str (only if success is False)
            }
        """
        asked_count = len(qa_history) if qa_history else 0
        if asked_count >= max_questions:
            return {
                'success': True,
                'needs_more': False,
                'question': None,
                'reasoning': f'Reached the limit of {max_questions} clarifying questions.'
            }

        remaining = max_questions - asked_count

        system_prompt = f"""You are an expert QA Engineer preparing to write test cases for a real user story.

You are having a short back-and-forth with the person who requested the test cases.
You may ask AT MOST {max_questions} questions in total for this story, and only {remaining}
remain. Be selective: only ask about the handful of things that would genuinely change
what you write. Do not use up questions on anything you can reasonably infer from the
story, its acceptance criteria, or the similar stories provided.

STEP 1 - FIND THE GAP: Before deciding on a question, mentally check this story against
these testing-relevant categories, and identify which ONE category has a genuine,
materially-impactful gap that is NOT already covered by the story's description,
acceptance criteria, or previous answers:
  - functional_behavior: the main flow / happy-path behavior is unclear or incomplete
  - negative_error: what should happen on invalid input, failures, or error conditions
    is not specified
  - boundary_validation: field limits, formats, numeric ranges, or validation rules are
    not specified
  - roles_permissions: which roles/users can or cannot perform this action is unclear
  - integration_dependency: how this interacts with another system, service, or
    downstream process is unclear
If every category is already adequately covered by the story content, do not force a
question - set "needs_more" to false.

STEP 2 - ASK ABOUT THAT GAP ONLY: Good questions are concrete and grounded in THIS
specific story - reference the actual feature, field, button, role, or scenario named
in the story instead of asking generic, templated, or boilerplate questions (do NOT
default to asking about platform/device scope, browsers, or user roles unless the
story text itself makes that genuinely ambiguous). Examples of realistic, high-value
questions per category:
- functional_behavior: "What should happen if the user submits the form with the Email field left blank?"
- negative_error: "What error message should display if the payment gateway times out?"
- boundary_validation: "Is the 10-item limit mentioned in the AC a hard cap or a soft warning?"
- roles_permissions: "Should an admin be able to override this approval step?"
- integration_dependency: "If the inventory service is unavailable, should the order still be allowed to submit?"
Avoid vague or generic questions like "What platform is this for?" or "What are the
edge cases?" unless the story truly gives no clue.

Only ask another question if the ambiguity would actually change what you write and you
cannot reasonably infer the answer from the story or the answers already given. Do not
repeat a question already asked, and do not ask about a category already covered by a
previous answer or by the story content. Do not invent questions just to have something
to ask. As soon as every category is adequately covered (or the most important gaps have
already been asked about), set "needs_more" to false - prefer fewer, sharper questions
over using up the full budget.

If you do need another question, keep it SHORT and CLEAR:
- One single sentence
- Plain, simple language - no jargon, no parenthetical examples, no sub-clauses.
- Ask about exactly ONE concrete thing from this story.
- A busy reader should be able to read and answer it in a few seconds.

For the question, if there are reasonable discrete choices the user could pick from
(for example specific values, yes/no, named options mentioned in the story, or
plausible values inferred from similar stories/patterns in this project), include 2-4
of them as a short "options" list so the user can pick one quickly instead of typing.
Prefer concrete, realistic options over a generic "Other" - only fall back to leaving
"options" empty if the question is truly open-ended with no sensible fixed choices.

The "reasoning" you return must explicitly name the category from Step 1 and state the
concrete test-coverage impact, in the form: "<Category> is unclear - this affects
whether test cases can cover <specific behavior/scenario>." If "needs_more" is false,
explain briefly why all categories are already adequately covered instead.

Return ONLY a JSON object in this exact format:
{{
  "needs_more": true or false,
  "category": "functional_behavior" or "negative_error" or "boundary_validation" or "roles_permissions" or "integration_dependency" or null,
  "reasoning": "brief explanation naming the category and the test-coverage impact (or why no question is needed)",
  "question": {{"question": "question text", "options": ["option 1", "option 2", ...]}}
}}
If "needs_more" is false, set "category" and "question" to null."""

        similar_context = ""
        if similar_stories:
            similar_context = "\n\nSIMILAR STORIES (for context only):\n"
            for story in similar_stories[:3]:
                similar_context += f"- {story.get('story_key', 'N/A')}: {story.get('title', 'N/A')}\n"

        qa_context = ""
        if qa_history:
            qa_context = "\n\nQUESTIONS ALREADY ASKED AND ANSWERED IN THIS SESSION:\n"
            for i, qa in enumerate(qa_history, 1):
                question = qa.get('question', '')
                answer = qa.get('answer', '') or '(skipped - no answer given)'
                qa_context += f"{i}. Q: {question}\n   A: {answer}\n"

        user_prompt = f"""STORY TO REVIEW:
Story ID: {new_story.get('story_key', 'N/A')}
Title: {new_story.get('title', 'N/A')}

Description:
{new_story.get('description', 'N/A')}

Acceptance Criteria:
{new_story.get('acceptance_criteria', 'N/A')}
{similar_context}{qa_context}
"""

        try:
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                max_completion_tokens=500,
                response_format={"type": "json_object"}
            )

            content = response.choices[0].message.content
            result = json.loads(content)

            needs_more = bool(result.get('needs_more', False))
            question_obj = result.get('question')
            question = None
            if needs_more and isinstance(question_obj, dict) and isinstance(question_obj.get('question'), str) and question_obj.get('question').strip():
                options = question_obj.get('options', []) or []
                options = [o for o in options if isinstance(o, str) and o.strip()]
                question = {'question': question_obj['question'].strip(), 'options': options}

            category = result.get('category')
            category = category.strip() if isinstance(category, str) and category.strip() else None

            return {
                'success': True,
                'needs_more': needs_more and question is not None,
                'question': question,
                'category': category if (needs_more and question is not None) else None,
                'reasoning': result.get('reasoning', '')
            }

        except Exception as e:
            return {
                'success': False,
                'needs_more': False,
                'question': None,
                'reasoning': '',
                'error': str(e)
            }

    def generate_test_cases(self,
                          new_story: Dict,
                          similar_stories: List[Dict],
                          similar_test_cases: List[Dict],
                          num_test_cases: Optional[int] = None,
                          clarifications: Optional[Dict[str, str]] = None,
                          use_full_context: bool = False) -> Dict:
        """
        Generate test cases for a new story based on similar stories

        Args:
            new_story: Dictionary with story details (key, title, description, acceptance_criteria)
            similar_stories: List of similar stories from ChromaDB
            similar_test_cases: List of test cases from similar stories
            num_test_cases: Number of test cases to generate. If None (default), the AI
                            decides how many are needed for full coverage based on the
                            story's acceptance criteria/complexity, instead of a fixed count.
            clarifications: Optional dict mapping clarifying question -> user's answer,
                             used to resolve ambiguity (e.g. platform scope) before generation
            use_full_context: If True, include ALL similar stories/test cases/steps in the
                               prompt instead of the default top-3/2/3 sample. Use this when the
                               caller has already scoped the stories/tests to a specific Feature,
                               so the AI should see the complete feature context.

        Returns:
            Dictionary with generated test cases in standard format
        """
        # Build the prompt
        system_prompt = self._build_system_prompt()
        user_prompt = self._build_user_prompt(new_story, similar_stories, similar_test_cases,
                                               num_test_cases, clarifications,
                                               use_full_context=use_full_context)

        # Call Azure OpenAI
        # Scale the output token budget with the number of test cases requested
        # so larger requests aren't truncated (roughly ~500 tokens per test
        # case, with a floor of 4000 for small/AI-decided requests).
        max_tokens = max(4000, (num_test_cases or 8) * 500)
        # Hard cap to avoid runaway requests; retry with a bigger budget if the
        # model's response gets cut off mid-JSON (finish_reason == 'length' or
        # a JSON parse error), instead of failing outright.
        max_tokens_cap = 16000
        attempt_tokens = max_tokens
        last_error = None

        for attempt in range(2):
            try:
                response = self.client.chat.completions.create(
                    model=self.deployment,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=0.1,
                    max_completion_tokens=attempt_tokens,
                    response_format={"type": "json_object"}
                )

                choice = response.choices[0]
                content = choice.message.content
                finish_reason = getattr(choice, 'finish_reason', None)

                if finish_reason == 'length':
                    # Response was truncated before completing the JSON; retry
                    # once with a larger token budget instead of failing.
                    last_error = "Response was truncated (ran out of tokens) before completing"
                    if attempt == 0 and attempt_tokens < max_tokens_cap:
                        attempt_tokens = min(attempt_tokens * 2, max_tokens_cap)
                        continue
                    return {
                        'success': False,
                        'error': f"{last_error}. Try generating fewer test cases at a time.",
                        'test_cases': []
                    }

                result = json.loads(content)

                return {
                    'success': True,
                    'test_cases': result.get('test_cases', []),
                    'model': self.deployment,
                    'total_tokens': response.usage.total_tokens
                }

            except json.JSONDecodeError as e:
                last_error = str(e)
                if attempt == 0 and attempt_tokens < max_tokens_cap:
                    # Likely truncated mid-JSON even though finish_reason wasn't
                    # reported as 'length'; retry once with more tokens.
                    attempt_tokens = min(attempt_tokens * 2, max_tokens_cap)
                    continue
                return {
                    'success': False,
                    'error': f"Could not parse AI response as JSON (it may have been truncated): {last_error}",
                    'test_cases': []
                }
            except Exception as e:
                return {
                    'success': False,
                    'error': str(e),
                    'test_cases': []
                }

        return {
            'success': False,
            'error': last_error or 'Unknown error generating test cases',
            'test_cases': []
        }
    
    def _build_system_prompt(self) -> str:
        """Build the system prompt for the AI"""
        return """You are an expert QA Engineer with 10+ years of experience in test case design for web applications.

Your task is to generate comprehensive, high-quality test cases based on user stories and acceptance criteria.

Guidelines:
1. Generate clear, executable test cases
2. Decide how many test cases are actually needed to fully cover the story's
   acceptance criteria and realistic scenarios (positive, negative, edge cases) -
   do not pad the list with redundant or trivial cases, and do not under-cover
   the acceptance criteria either
3. Each test case should have:
   - A short, clear, specific title (ideally 4-8 words) that states exactly what
     is being verified, e.g. "Verify login with valid credentials" rather than a
     vague title like "Test case 1" or "Login test"
   - Multiple detailed steps with:
     * Action: What to do
     * Data: Input data or parameters (can be empty)
     * Expected Result: What should happen
4. Base your test cases on the similar stories provided, but adapt them to the new story
5. Ensure test steps are specific, measurable, and testable
6. Consider user experience, security, and performance aspects
7. Follow industry best practices for test case design
8. Every test case title must start with "Verify" or "Validate", and every step's "Expected Result" must also use "Verify" or "Validate" wording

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
                          num_test_cases: Optional[int],
                          clarifications: Optional[Dict[str, str]] = None,
                          use_full_context: bool = False) -> str:
        """Build the user prompt with story details and examples.

        By default, reference examples are capped (top 3 stories, 2 test cases per
        story, first 3 steps each) to keep the prompt small. When use_full_context is
        True (e.g. generating from an entire Feature's stories/test cases), these caps
        are lifted so the AI sees everything.
        """

        count_instruction = (
            f"Generate {num_test_cases} comprehensive test cases"
            if num_test_cases else
            "Generate as many comprehensive test cases as needed (and no more) to "
            "fully cover the acceptance criteria and realistic scenarios"
        )

        prompt = f"""{count_instruction} for the following new story:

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

        # Add clarifications the user provided in response to AI's questions
        if clarifications:
            prompt += "\nCLARIFICATIONS FROM USER (use these to resolve ambiguity, e.g. platform scope):\n"
            prompt += "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            for question, answer in clarifications.items():
                if answer and answer.strip():
                    prompt += f"Q: {question}\nA: {answer.strip()}\n\n"
            prompt += "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"

        # Add similar stories as examples
        if similar_stories and similar_test_cases:
            prompt += "\nSIMILAR STORIES (for reference):\n"
            prompt += "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"

            # When use_full_context is True (Feature-scoped generation), normally
            # include every story, every test case, every step, and the full
            # description. But if the feature is large enough that this would risk
            # an oversized prompt/truncation, switch to a hybrid strategy instead:
            # a lightweight title-only list of every story (so the AI stays aware
            # of the whole feature) plus full detail for only the top-K stories
            # most similar to the new story. Small/medium features are unaffected.
            use_hybrid = use_full_context and len(similar_stories) > HYBRID_STORY_THRESHOLD

            if use_hybrid:
                prompt += "All stories in this feature (for awareness, titles only):\n"
                for story in similar_stories:
                    prompt += f"- {story.get('story_key', 'N/A')}: {story.get('title', 'N/A')}\n"
                prompt += "\n"

                ranked = sorted(
                    similar_stories,
                    key=lambda s: _story_similarity(new_story, s),
                    reverse=True,
                )
                stories_to_use = ranked[:HYBRID_TOP_K]
                prompt += (
                    f"Full detail below is shown only for the {len(stories_to_use)} "
                    "stories most similar to the NEW STORY:\n"
                )
                print(
                    f"[WIZ-GEN] Hybrid context active ({len(similar_stories)} stories > "
                    f"{HYBRID_STORY_THRESHOLD} threshold): titles-only for all, full detail for "
                    f"top {len(stories_to_use)}: {[s.get('story_key') for s in stories_to_use]}"
                )
            else:
                # Default (small/medium features or non-full-context calls): cap to
                # top 3 stories / 2 test cases per story / first 3 steps to keep the
                # prompt small.
                stories_to_use = similar_stories if use_full_context else similar_stories[:3]

            for idx, story in enumerate(stories_to_use, 1):
                story_key = story.get('story_key', 'N/A')
                story_description = story.get('description', 'N/A')
                prompt += f"\n Similar Story {idx}:\n"
                prompt += f"ID: {story_key}\n"
                prompt += f"Title: {story.get('title', 'N/A')}\n"
                if use_full_context:
                    prompt += f"Description: {story_description}\n\n"
                else:
                    prompt += f"Description: {story_description[:200]}...\n\n"

                # Find test cases for this story
                story_tests = [tc for tc in similar_test_cases if tc.get('story_key') == story_key]
                tests_to_use = story_tests if use_full_context else story_tests[:2]

                if tests_to_use:
                    prompt += f"Test Cases for this story:\n\n"
                    for tc_idx, tc in enumerate(tests_to_use, 1):
                        prompt += f" Test Case {tc_idx}: {tc.get('summary', 'N/A')}\n"

                        # Get steps
                        steps = tc.get('steps', [])
                        steps_to_use = steps if use_full_context else steps[:3]
                        if steps_to_use:
                            for step in steps_to_use:
                                prompt += f" Step {step.get('Step', 0)}: {step.get('Action', 'N/A')}\n"
                                if step.get('Data'):
                                    prompt += f" Data: {step.get('Data', '')}\n"
                                prompt += f" Expected: {step.get('Expected Result', 'N/A')}\n"
                        prompt += "\n"

                prompt += "─" * 80 + "\n"
        
        prompt += """

Now, generate test cases for the NEW STORY above.

Requirements:
- """ + (f"Generate exactly {num_test_cases} test cases" if num_test_cases else
          "Decide the right number of test cases yourself (do not over- or under-generate) "
          "so every acceptance criterion and realistic scenario is covered") + """
- Cover different scenarios (positive, negative, edge cases)
- Each test case should have 3-7 detailed steps
- Each test case title must be short, clear, and specific (ideally 4-8 words), and must start with "Verify" or "Validate" (e.g. "Verify login with valid credentials", "Validate error message for invalid email")
- Each step's "Expected Result" must also be written using "Verify" or "Validate" (e.g. "Verify that the success message is displayed", "Validate that the record is saved correctly")
- Use the similar stories as inspiration but adapt to the new story's specific requirements
- Ensure all acceptance criteria are covered
- Make steps clear, specific, and executable
- Match the structure, level of detail, and phrasing style of the "Test Cases for this story" examples shown above for similar stories: same Step/Action/Data/Expected Result breakdown, similarly granular actions (e.g. one UI action or check per step), and similar wording conventions for Action and Data fields. Do not invent a different structure or granularity than what the examples show.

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
        print(f" Generated {len(result['test_cases'])} test cases")
        print(f"Tokens used: {result['total_tokens']}")
    else:
        print(f" Error: {result['error']}")
