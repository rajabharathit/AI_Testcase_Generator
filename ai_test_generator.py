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

    def generate_all_clarifying_questions(self,
                                           new_story: Dict,
                                           similar_stories: Optional[List[Dict]] = None,
                                           similar_test_cases: Optional[List[Dict]] = None,
                                           previous_qa: Optional[List[Dict]] = None,
                                           missing_details: Optional[List[str]] = None) -> Dict:
        """
        Ask the AI, in a single pass, to analyze this story AGAINST the other
        stories (and their test cases) already done in the same epic, and
        return every clarifying question whose answer would most increase the
        story's testing-confidence score - all at once, rather than iterating
        one question at a time. There is no fixed count or one-per-category
        cap: the AI decides how many questions are actually needed (could be
        1, could be several for the same category) based on what similar
        stories in this epic typically needed to be unambiguous.

        Args:
            new_story: Dictionary with story details (story_key, title, description, acceptance_criteria)
            similar_stories: Other stories from the same epic/feature, used so the AI can see
                            the level of detail and typical patterns (roles, validation rules,
                            integration points, etc.) already established in this epic.
            similar_test_cases: Test cases already written for this epic's other stories, used so
                            the AI can see what was actually tested for similar stories - a strong
                            signal of what information this story is still missing.
            previous_qa: Clarifying questions already asked (and answered) for this story in
                            earlier rounds, as [{'question': str, 'answer': str}, ...]. Used so a
                            second/third round only asks about gaps that are STILL missing after
                            those answers, instead of repeating what's already been resolved.
            missing_details: The concrete gaps already identified by assess_story_confidence's
                            'missing_details' for this story. When provided, these are the gaps
                            that MUST be turned into questions (one or more per item), so the
                            questions generated here line up with the confidence score shown to
                            the user instead of being independently (and inconsistently) judged.

        Returns:
            Dictionary:
            {
                'success': bool,
                'questions': [
                    {'category': str, 'question': str, 'options': List[str], 'reasoning': str},
                    ...
                ],
                'error': str (only if success is False)
            }
        """
        system_prompt = """You are an expert QA Engineer preparing to write test cases for a real user story.

The story currently has too little detail to write complete, unambiguous test cases. Your job
is to return the clarifying questions whose answers would most raise this story's testing-
confidence score, all at once (not one at a time). A user has to sit down and answer all of
these in one go, so keep the SET AS SMALL AS POSSIBLE while still closing the real gaps -
merge closely related gaps into a single question wherever they can share one answer, and never
ask two separate questions about the same underlying topic. There is no fixed set of topics or
categories to cover - ask whatever genuinely needs clarifying for THIS specific story, and
nothing else. Do not force questions into predefined buckets (e.g. do not mechanically generate
one question each for "functional", "negative", "boundary", "roles", "integration" etc.).

IMPORTANT - ask from a TESTING point of view, not a development/implementation point of view.
A tester needs to know WHAT behavior, condition, or outcome to verify - not HOW the feature is
built internally. Do NOT ask about implementation/engineering details such as exact analytics or
tracking payload fields, internal data sources, specific UI animation/spinner mechanics, or
backend/API internals - those don't change what a tester checks and aren't genuine testing gaps.
Every question should read like something a QA engineer would ask to know what to verify, e.g.
"What should happen if no promotions are available?" or "Can more than one role access this
screen?" - not an engineering clarification like "what fields should the tracking event include?".

Prioritize ruthlessly by impact: only ask about gaps that would each block multiple test cases
or resolve major ambiguity in what needs to be verified. Skip minor, cosmetic, or "nice to know"
details that a reasonable tester could assume without materially risking an incorrect test case -
those should simply be left out rather than turned into a question.

This is a ONE-SHOT opportunity to get the story ready for testing - there is no benefit to holding
a genuinely useful testing question back for "later". Ask the normal, sensible questions whose
answers are needed to confidently write complete test steps and expected results for the main
flow, the important variations, and the key success/failure conditions - the aim is for a
reasonable, practical set of answers to be enough to write solid test cases, NOT to interrogate
every possible nuance or chase an exact score. If a normal, moderate set of questions is already
enough to write accurate test cases, stop there - do not keep digging for more depth than a
tester would realistically need.

Use the OTHER STORIES FROM THIS EPIC and their TEST CASES (provided below, if any) as context
for what level of detail is normal in this epic, and to infer established conventions - but the
questions themselves must come from a genuine read of THIS story's own content (title,
description, acceptance criteria), not from a generic checklist. If a detail was already
established as a project-wide convention in those similar stories/tests, do not ask about it
again.

ALSO check whether the title promises something the description/acceptance criteria never
actually explain (a feature, action, role, or outcome named in the title but not covered in the
description/AC). If so, ask a question to close that gap - e.g. if the title is "Bulk export of
reports" but the description only talks about exporting a single report, ask what bulk export
should actually do. Do not ask this if the title is just a short, generic label of what the
description/AC already fully explain.

Before writing each question, ask yourself: "If I didn't know the answer to this, could I not
write a correct test case verifying this story's behavior?" Only include questions that pass
that test, AND that a tester (not a developer) would actually need answered. Do not ask about
anything that is already clear from the story text, already covered by an established epic
convention, or that is a generic/boilerplate/implementation-only concern not actually raised by
this story.

If a list of CONFIRMED MISSING DETAILS is provided below, those are the exact gaps a separate
confidence review identified as currently holding the score down for this exact story - make sure
every one of them is actually addressed by a question (merge genuinely related ones into a single
question, but never drop a real testing gap just to keep the list short). Each question should be
a plain, NORMAL, single-focus question - not deep, multi-part, or exhaustively detailed - but it
must be specific enough that a direct answer fully removes that ambiguity, not just partially
touches it. Do NOT copy their wording verbatim: those gap descriptions are often compound (listing
several related things at once, e.g. "time window, status flags, eligibility rules") - distill
each into the single most important, simply-worded question rather than cramming the whole
compound description into one long question, and merge overlapping ones together instead of
asking about each separately. The goal is that once all questions here are answered, combined
with what's already known, the story should be genuinely ready for testing - not just slightly
improved.

If PREVIOUSLY ASKED QUESTIONS AND ANSWERS are provided below, this is a follow-up round: treat
those answers as already-established facts about the story. Re-read the story, the epic
patterns, AND those answers together, then ask ONLY about gaps that are STILL missing or still
unclear after accounting for those answers. Never repeat a question that was already asked, and
never ask about something an existing answer already resolved. If the previous answers, combined
with the story and epic context, now make the story clear enough to write accurate test cases,
return an empty "questions" list.

Good questions are concrete and grounded in THIS specific story - reference the actual feature,
field, button, role, or scenario named in the story instead of asking generic, templated, or
boilerplate questions. For example, if the story is about a password reset link, a genuine
question might be "How long should the password reset link stay valid before it expires?" - not
a generic "What are the edge cases?" or "What platform is this for?". Avoid vague, templated, or
boilerplate questions entirely; every question must be something only this particular story
would prompt you to ask.

Keep each question SHORT and CLEAR:
- One single sentence, ideally under 15 words.
- Plain, simple language - no jargon, no parenthetical examples, no sub-clauses, no "e.g." lists,
  no semicolons or "and/or" chains joining multiple questions into one.
- Ask about exactly ONE concrete thing from this story - if you catch yourself joining two
  questions with "and", split them into two separate question entries instead.
- A busy reader should be able to read and answer it in a few seconds, not study a paragraph.
- Bad (too detailed): "What is the definition/source of truth for what counts as an 'active'
  promotion, including the time window, status flags, and eligibility rules?"
- Good (short, single-focus): "What makes a promotion count as 'active'?"

For each question, if there are reasonable discrete choices the user could pick from -
including values, roles, or behaviors seen in the similar stories/tests from this epic -
include 2-4 of them as a short "options" list so the user can pick one quickly instead of
typing. Prefer concrete, realistic options grounded in this epic's own patterns over a
generic "Other" - only leave "options" empty if the question is truly open-ended with no
sensible fixed choices.

For each question's "reasoning", write ONE short sentence (under 15 words) stating the concrete
test-coverage impact, e.g. "Needed to test which promotions should display." Do not list multiple
scenarios or clauses in the reasoning - keep it to the single most important impact. Do not
mention or invent a category name.

Return ONLY a JSON object in this exact format:
{
  "questions": [
    {
      "question": "question text",
      "options": ["option 1", "option 2", ...],
      "reasoning": "brief explanation of the concrete test-coverage impact"
    }
  ]
}
If the story is already clear enough to write accurate test cases, return an empty "questions" list."""

        similar_context = ""
        if similar_stories:
            similar_context += "\n\nOTHER STORIES IN THIS EPIC (for context on typical level of detail):\n"
            for s in similar_stories[:5]:
                similar_context += (
                    f"- {s.get('story_key', 'N/A')}: {s.get('title', 'N/A')}\n"
                    f"  Description: {(s.get('description', '') or '')[:300]}\n"
                    f"  Acceptance Criteria: {(s.get('acceptance_criteria', '') or '')[:300]}\n"
                )
        if similar_test_cases:
            similar_context += "\n\nTEST CASES ALREADY WRITTEN FOR THIS EPIC (what was actually tested):\n"
            for tc in similar_test_cases[:8]:
                similar_context += (
                    f"- [{tc.get('story_key', 'N/A')}] {tc.get('title', 'N/A')}\n"
                )

        previous_qa_context = ""
        if previous_qa:
            previous_qa_context += "\n\nPREVIOUSLY ASKED QUESTIONS AND ANSWERS (already established - do not repeat or re-ask these):\n"
            for qa in previous_qa:
                question = (qa.get('question') or '').strip()
                answer = (qa.get('answer') or '').strip() or "(no answer given)"
                if question:
                    previous_qa_context += f"- Q: {question}\n  A: {answer}\n"

        missing_details_context = ""
        clean_missing_details = [m.strip() for m in (missing_details or []) if isinstance(m, str) and m.strip()]
        if clean_missing_details:
            missing_details_context += "\n\nCONFIRMED MISSING DETAILS (must each become at least one question):\n"
            for m in clean_missing_details:
                missing_details_context += f"- {m}\n"

        user_prompt = f"""STORY TO REVIEW:
Story ID: {new_story.get('story_key', 'N/A')}
Title: {new_story.get('title', 'N/A')}

Description:
{new_story.get('description', 'N/A')}

Acceptance Criteria:
{new_story.get('acceptance_criteria', 'N/A')}
{similar_context}
{previous_qa_context}
{missing_details_context}
"""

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

            content = response.choices[0].message.content
            if not content or not content.strip():
                return {
                    'success': False,
                    'questions': [],
                    'error': 'Empty response from AI (response may have been truncated).'
                }
            result = json.loads(content)

            raw_questions = result.get('questions') or []
            questions = []
            for q in raw_questions:
                if not isinstance(q, dict):
                    continue
                question_text = q.get('question')
                if not isinstance(question_text, str) or not question_text.strip():
                    continue
                options = q.get('options', []) or []
                options = [o for o in options if isinstance(o, str) and o.strip()]
                questions.append({
                    'question': question_text.strip(),
                    'options': options,
                    'reasoning': q.get('reasoning', '') if isinstance(q.get('reasoning'), str) else ''
                })

            return {
                'success': True,
                'questions': questions
            }

        except Exception as e:
            return {
                'success': False,
                'questions': [],
                'error': str(e)
            }

    def assess_story_confidence(self,
                                 new_story: Dict,
                                 qa_history: Optional[List[Dict]] = None,
                                 similar_stories: Optional[List[Dict]] = None,
                                 similar_test_cases: Optional[List[Dict]] = None) -> Dict:
        """
        Ask the AI for a single holistic confidence score (0-100) representing
        how ready this story is for writing complete, unambiguous test cases -
        based on the actual content supplied: the story's own description/AC,
        any clarification Q&A already given, and the epic's sibling stories/
        test cases as context for what level of detail is normal here. There
        is no fixed category checklist driving the score.

        This is a one-shot assessment (not iterative) - call it once before
        generation, and again after each round of clarifying answers.

        Args:
            new_story: Dictionary with story details (story_key, title, description, acceptance_criteria)
            qa_history: Optional list of {'question': str, 'answer': str} already answered,
                        used so answered gaps count toward the score.
            similar_stories: Other stories from the same epic, used as context for what
                        "fully specified" normally looks like in this epic.
            similar_test_cases: Test cases already written for this epic's other stories,
                        used as further context for what level of detail is expected.

        Returns:
            Dictionary:
            {
                'success': bool,
                'overall_confidence': int (0-100),
                'missing_details': List[str] (concrete gaps still unresolved, as plain text),
                'reasoning': str,
                'error': str (only if success is False)
            }
        """
        system_prompt = """You are an expert QA Engineer reviewing a user story before writing test cases for it.

Your job is to give ONE overall confidence score (0-100) representing how ready this story is
for writing GOOD, PRACTICAL test cases from a TESTING point of view - not from an engineering/
implementation point of view. Base it purely on the actual content given to you: the story's
own description and acceptance criteria, any clarification Q&A already answered, and - if
provided - other stories and test cases already done in the same epic (used only as context for
what level of detail is normal in this epic, not as a fixed checklist).

IMPORTANT - think like a tester, not a developer: a tester needs to know WHAT to verify (the
expected behavior, inputs, outputs, conditions, and user-visible outcomes), not HOW it is built
internally. Do NOT penalize the score for missing low-level implementation/engineering details
that a developer would need but a tester would not - e.g. exact analytics/tracking payload
field names, internal data formats, specific UI component behavior (spinner timing, animation
details), or backend/API implementation specifics - unless the story's own acceptance criteria
explicitly calls those out as behavior to verify. Those are implementation concerns, not testing
gaps.

Genuinely read the story and ask yourself: "Is there enough here to verify the main behavior,
the important variations, and the key success/failure conditions, without guessing?" The score
should reflect that holistic, testing-focused judgment:
  - 100 = the main flow, important variations, and key success/failure conditions are all
    clear enough to verify
  - 50 = the main flow is understandable but meaningful testing scenarios are still unclear
  - 0 = even the main flow/behavior to verify is unclear

Give a good/high score once there is enough information to write solid test cases, even if a
few minor clarifications would still help - do not withhold a high score just because every
last implementation nuance isn't spelled out. It is fine, and expected, to still have a few
genuinely useful testing questions left to ask even when the score is good.

If "Clarifications already answered" are provided below, treat every clearly-answered question as
a RESOLVED gap - that specific ambiguity no longer counts against the score at all, even if the
answer is short, as long as it actually states the behavior/rule/value asked for. Only keep
counting a clarification against the score if the answer was skipped, or is genuinely too vague
to tell a tester what to do. The score must visibly go up as real testing ambiguities get
answered round over round - if the same gaps keep being answered but the score barely moves, you
are being too strict; re-evaluate generously once the information is actually present.

ALSO check that the title is actually covered by the description and acceptance criteria: does
the description/AC actually explain the capability or behavior the title promises? If the title
mentions something (a feature, action, role, or outcome) that the description and acceptance
criteria never explain or cover, treat that as a concrete gap - it means a tester cannot tell
what to verify for that part of the title. Lower the score accordingly and list it in
"missing_details" (e.g. "title mentions 'bulk export' but the description/AC never explain what
bulk export should do"). Do not penalize if the title is simply a short, generic label of what
the description/AC already fully explain - only flag it when there is a genuine, unexplained gap
between what the title claims and what the description/AC actually cover.

List any concrete, still-missing details that are preventing a higher score as short plain-text
phrases in "missing_details", written from a TESTING perspective (what behavior/condition needs
to be verified or clarified) rather than an implementation perspective - e.g. "expected behavior
when the promotion list is empty is not defined" or "maximum length allowed for the discount
code is not specified". Avoid implementation-only details (e.g. tracking payload fields, internal
data sources, exact UI animation/spinner mechanics) unless the story's acceptance criteria
explicitly requires verifying them. Leave "missing_details" empty if nothing concrete is missing.

Return ONLY a JSON object in this exact format:
{
  "overall_confidence": 0-100,
  "missing_details": ["concrete missing detail 1", "concrete missing detail 2", ...],
  "reasoning": "a few sentences explaining what is and isn't covered, grounded in this story's actual content"
}"""

        qa_context = ""
        if qa_history:
            qa_context = "\n\nClarifications already answered:\n"
            for i, qa in enumerate(qa_history, 1):
                question = qa.get('question', '')
                answer = qa.get('answer', '') or '(skipped - no answer given)'
                qa_context += f"{i}. Q: {question}\n   A: {answer}\n"

        epic_context = ""
        if similar_stories:
            epic_context += "\n\nOTHER STORIES IN THIS EPIC (context on typical level of detail):\n"
            for s in similar_stories[:5]:
                epic_context += (
                    f"- {s.get('story_key', 'N/A')}: {s.get('title', 'N/A')}\n"
                    f"  Description: {(s.get('description', '') or '')[:300]}\n"
                    f"  Acceptance Criteria: {(s.get('acceptance_criteria', '') or '')[:300]}\n"
                )
        if similar_test_cases:
            epic_context += "\n\nTEST CASES ALREADY WRITTEN FOR THIS EPIC (what was actually tested):\n"
            for tc in similar_test_cases[:8]:
                epic_context += f"- [{tc.get('story_key', 'N/A')}] {tc.get('title', 'N/A')}\n"

        user_prompt = f"""Story: {new_story.get('title', 'N/A')}

Description:
{new_story.get('description', 'N/A')}

Acceptance Criteria:
{new_story.get('acceptance_criteria', 'N/A')}
{qa_context}{epic_context}"""

        try:
            print(
                f"[CONFIDENCE] Calling AI for '{new_story.get('story_key', 'N/A')}' "
                f"with {len(qa_history or [])} answered Q&A - sent prompt:\n{user_prompt}"
            )
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                max_completion_tokens=600,
                response_format={"type": "json_object"}
            )

            content = response.choices[0].message.content
            print(f"[CONFIDENCE] Raw AI response for '{new_story.get('story_key', 'N/A')}': {content}")
            result = json.loads(content)

            try:
                overall_confidence = int(result.get('overall_confidence', 0))
            except (TypeError, ValueError):
                overall_confidence = 0
            overall_confidence = max(0, min(100, overall_confidence))

            missing_details = result.get('missing_details') or []
            missing_details = [m.strip() for m in missing_details if isinstance(m, str) and m.strip()]

            return {
                'success': True,
                'overall_confidence': overall_confidence,
                'missing_details': missing_details,
                'reasoning': result.get('reasoning', '') if isinstance(result.get('reasoning'), str) else ''
            }

        except Exception as e:
            return {
                'success': False,
                'overall_confidence': 0,
                'missing_details': [],
                'reasoning': '',
                'error': str(e)
            }

    def generate_test_cases(self,
                          new_story: Dict,
                          similar_stories: List[Dict],
                          similar_test_cases: List[Dict],
                          num_test_cases: Optional[int] = None,
                          clarifications: Optional[Dict[str, str]] = None,
                          use_full_context: bool = False,
                          process_notes: Optional[str] = None) -> Dict:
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
            process_notes: Optional free-text business/process knowledge supplied by the user
                            (e.g. portal names, HD vs DS invoicing mechanics, field/button
                            names) that the AI should use to ground step-level details.

        Returns:
            Dictionary with generated test cases in standard format
        """
        # Build the prompt
        system_prompt = self._build_system_prompt()
        user_prompt = self._build_user_prompt(new_story, similar_stories, similar_test_cases,
                                               num_test_cases, clarifications,
                                               use_full_context=use_full_context,
                                               process_notes=process_notes)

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
4. Generate test cases ONLY for the NEW STORY given to you. The other stories from the
   same epic (and their existing test cases) that are provided are CONTEXT ONLY - use them
   solely to understand the epic's domain, conventions, level of detail, and phrasing style.
   Do NOT write test cases for those other stories, do NOT test functionality that belongs
   to those other stories but isn't part of the NEW STORY's description/acceptance criteria,
   and do NOT copy their scenarios wholesale - every test case and step you output must map
   back to something the NEW STORY actually describes or implies.
5. Ensure test steps are specific, measurable, and testable
6. Consider user experience, security, and performance aspects
7. Follow industry best practices for test case design
8. Every test case title must start with "Verify" or "Validate". Every step's "Expected Result" must be a plain factual statement of the outcome - use wording like "should be", "should", or "is" (e.g. "The DevTools panel should be open", "The request should contain the page load event identifier", "The CLP page is loaded successfully") - and must NOT start with or contain "Verify" or "Validate".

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
                          use_full_context: bool = False,
                          process_notes: Optional[str] = None) -> str:
        """Build the user prompt with story details and examples.

        By default, reference examples are capped (top 3 stories, 2 test cases per
        story, first 3 steps each) to keep the prompt small. When use_full_context is
        True (e.g. generating from an entire Feature's stories/test cases), these caps
        are lifted so the AI sees everything.

        process_notes: Optional free-text business/process knowledge (portal names,
        item-type mechanics, field/button names, etc.) the user has saved for this
        epic/feature. When present, it takes priority over generic assumptions when
        writing step-level details.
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

        # Add user-supplied process/business knowledge notes for this epic, if any.
        # This takes priority over generic assumptions when writing granular,
        # portal/field/button-level steps for multi-step business operations
        # (invoicing, revenue share, cancellation, returns, etc.).
        if process_notes and process_notes.strip():
            prompt += (
                "\nPROCESS / BUSINESS KNOWLEDGE NOTES (authoritative - use these exact portal "
                "names, field names, button labels, and step sequences wherever they apply "
                "instead of guessing or writing a generic step):\n"
            )
            prompt += "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            prompt += process_notes.strip() + "\n"
            prompt += "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"

        # Add similar stories as examples
        if similar_stories and similar_test_cases:
            prompt += (
                "\nOTHER STORIES IN THIS EPIC - CONTEXT ONLY, DO NOT GENERATE TEST CASES FOR THESE:\n"
                "These are shown only so you understand the epic's domain, conventions, level of "
                "detail, and phrasing style. Do not write test cases for them and do not test "
                "functionality that belongs only to them.\n"
            )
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

Now, generate test cases ONLY for the NEW STORY above - not for any of the other stories shown.

Requirements:
- """ + (f"Generate exactly {num_test_cases} test cases" if num_test_cases else
          "Decide the right number of test cases yourself (do not over- or under-generate) "
          "so every acceptance criterion and realistic scenario is covered") + """
- Every test case must test something the NEW STORY's title, description, or acceptance
  criteria actually describes or implies. Do not include test cases or steps that only test
  functionality belonging to the other stories/epic context shown above.
- Cover different scenarios (positive, negative, edge cases)
- Each test case should have 3-7 detailed steps
- Each test case title must be short, clear, and specific (ideally 4-8 words), and must start with "Verify" or "Validate" (e.g. "Verify login with valid credentials", "Validate error message for invalid email")
- Each step's "Expected Result" must be a plain factual statement of what should happen, using wording like "should be", "should", or "is" - NOT "Verify" or "Validate" (e.g. "The success message should be displayed", "The record should be saved correctly", "The page is loaded without errors")
- Use the other stories/epic context only to match conventions and understand the domain - do not borrow their specific scenarios unless the NEW STORY also covers that scenario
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
