import json
import os
import re

from app.core.config import get_settings

try:
    from groq import Groq
except ImportError:  # pragma: no cover
    Groq = None


def _settings():
    return get_settings()


PARTIAL_SCORE = 40
PASSING_SCORE = 60
INTRO_CONTEXT_QUESTION_COUNT = 2
REQUIRED_TECHNICAL_QUESTIONS = 15
INCOMPLETE_REVIEW_ANSWER_THRESHOLD = REQUIRED_TECHNICAL_QUESTIONS

TOPIC_KEYWORDS = {
    'data_science': [
        'model',
        'dataset',
        'feature',
        'training',
        'testing',
        'validation',
        'algorithm',
        'regression',
        'classification',
        'accuracy',
        'precision',
        'recall',
        'overfitting',
        'underfitting',
        'cross-validation',
        'imputation',
    ],
    'java': [
        'oop',
        'class',
        'object',
        'inheritance',
        'polymorphism',
        'encapsulation',
        'abstraction',
        'collection',
        'exception',
        'thread',
        'spring',
        'jvm',
    ],
    'react': [
        'component',
        'props',
        'state',
        'hooks',
        'useeffect',
        'memo',
        'render',
        'virtual dom',
        'context',
    ],
    'python': [
        'function',
        'list',
        'dict',
        'decorator',
        'generator',
        'class',
        'exception',
        'django',
        'flask',
    ],
    'node': [
        'event loop',
        'async',
        'promise',
        'express',
        'middleware',
        'api',
        'callback',
        'stream',
    ],
}


def _normalize_text(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def _float_setting(name, default):
    settings = _settings()
    value = getattr(settings, name.lower(), None) or os.environ.get(name, default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _is_timeout_exception(error):
    name = error.__class__.__name__.lower()
    message = str(error).lower()
    return 'timeout' in name or 'timed out' in message or 'read timed out' in message


def _topic_family(topic):
    topic_lower = _normalize_text(topic).lower()
    if any(item in topic_lower for item in ('data science', 'machine learning', 'ml', 'ai/ml')):
        return 'data_science'
    for key in TOPIC_KEYWORDS:
        if key in topic_lower:
            return key
    return ''


def _is_explicit_complete_short_answer(answer):
    answer_lower = _normalize_text(answer).lower()
    return bool(
        re.search(
            r"\b(no|not|don't|dont|didn't|didnt|never|nope|not sure|i do not|i don't|i have not|i haven't|i did not)\b",
            answer_lower,
        )
    )


def _is_complete_answer(answer):
    words = _normalize_text(answer).split()
    if _is_explicit_complete_short_answer(answer) and len(words) >= 4:
        return True
    return len(words) >= 5


def _is_topic_related(question, answer, topic):
    topic_key = _topic_family(topic)
    expected = TOPIC_KEYWORDS.get(topic_key, [])
    if not expected:
        return True

    answer_lower = _normalize_text(answer).lower()
    question_lower = _normalize_text(question).lower()
    if 'introduc' in question_lower and not any(item in question_lower for item in ('project', 'hands-on', 'experience')):
        return True

    topic_tokens = [
        token
        for token in re.split(r'[^a-z0-9+#.]+', _normalize_text(topic).lower())
        if len(token) >= 3 and token not in {'developer', 'interview', 'mock'}
    ]
    return any(item in answer_lower for item in expected) or any(token in answer_lower for token in topic_tokens)


def _found_topic_keywords(answer, topic):
    topic_key = _topic_family(topic)
    expected = TOPIC_KEYWORDS.get(topic_key, [])
    answer_lower = _normalize_text(answer).lower()
    return [item for item in expected if item in answer_lower]


def _question_focus_terms(question):
    ignored = {
        'could', 'please', 'give', 'brief', 'about', 'yourself', 'tell',
        'relevant', 'with', 'have', 'done', 'what', 'why', 'how', 'the',
        'and', 'for', 'you', 'your', 'explain', 'describe', 'developer',
        'interview', 'question', 'work', 'worked', 'hands', 'project',
        'projects',
    }
    return [
        token
        for token in re.split(r'[^a-z0-9+#.]+', _normalize_text(question).lower())
        if len(token) >= 4 and token not in ignored
    ][:8]


CONCEPT_EXPECTATIONS = [
    {
        'pattern': re.compile(r'\bcross[-\s]?validation\b', re.I),
        'keywords': [
            'fold',
            'k-fold',
            'train',
            'test',
            'hold-out',
            'generalization',
            'unseen',
            'overfitting',
            'performance',
        ],
        'missing': ['k-fold splits', 'train/test validation', 'generalization', 'overfitting detection'],
        'ideal_answer': (
            'Cross-validation splits data into multiple train/validation folds, trains the model on some folds, '
            'tests on held-out folds, and averages performance to estimate generalization and reduce overfitting risk.'
        ),
    },
    {
        'pattern': re.compile(r'\bmissing data\b|\bmissing values\b', re.I),
        'keywords': [
            'impute',
            'imputation',
            'mean',
            'median',
            'mode',
            'drop',
            'remove',
            'null',
            'outlier',
            'pattern',
        ],
        'missing': ['imputation', 'dropping rows/columns', 'missing-value pattern analysis'],
        'ideal_answer': (
            'Handle missing data by checking the missingness pattern, imputing with mean/median/mode or model-based '
            'methods where suitable, or dropping rows/columns when justified, then validating impact on analysis.'
        ),
    },
    {
        'pattern': re.compile(r'\boverfitting\b.*\bunderfitting\b|\bunderfitting\b.*\boverfitting\b', re.I),
        'keywords': [
            'bias',
            'variance',
            'training',
            'test',
            'regularization',
            'cross-validation',
            'more data',
            'simpler',
            'complex',
            'features',
        ],
        'missing': ['bias/variance', 'train-test performance gap', 'regularization', 'model complexity'],
        'ideal_answer': (
            'Overfitting means the model memorizes training data and performs poorly on unseen data; underfitting means '
            'the model is too simple to learn patterns. Mitigate with validation, regularization, data, feature tuning, '
            'and controlling model complexity.'
        ),
    },
    {
        'pattern': re.compile(r'\bstate\b.*\bfunctional component|\bfunctional component\b.*\bstate\b', re.I),
        'keywords': [
            'usestate',
            'use state',
            'usereducer',
            'use reducer',
            'context',
            'props',
            'hook',
            'setstate',
        ],
        'missing': ['useState hook', 'useReducer', 'Context/props state flow'],
        'ideal_answer': (
            'In React functional components, state is managed with hooks like useState for local state, useReducer for '
            'complex state transitions, and Context or external stores for shared state.'
        ),
    },
    {
        'pattern': re.compile(r'\bredux\b.*\bflow\b|\bflow\b.*\bredux\b', re.I),
        'keywords': ['action', 'dispatch', 'reducer', 'store', 'selector', 'state', 'subscribe'],
        'missing': ['dispatch action', 'reducer updates state', 'store/selectors'],
        'ideal_answer': (
            'Redux flow is: UI dispatches an action, reducers compute the next immutable state, the store updates, and '
            'components read the new state through selectors.'
        ),
    },
]


def _concept_expectation(question):
    question_text = _normalize_text(question)
    for expectation in CONCEPT_EXPECTATIONS:
        if expectation['pattern'].search(question_text):
            return expectation
    return None


def _content_words(value):
    ignored = {
        'what', 'why', 'how', 'can', 'could', 'please', 'tell', 'explain',
        'describe', 'difference', 'between', 'during', 'phase', 'model',
        'data', 'dataset', 'machine', 'learning', 'important', 'evaluation',
        'question', 'answer', 'both', 'because', 'properly', 'basically',
    }
    return [
        token
        for token in re.split(r'[^a-z0-9+#.]+', _normalize_text(value).lower())
        if len(token) >= 4 and token not in ignored
    ]


def _repeats_question_without_answer(question, answer):
    question_words = set(_content_words(question))
    answer_words = _content_words(answer)
    if not question_words or not answer_words:
        return False
    overlap = [word for word in answer_words if word in question_words]
    new_words = [word for word in answer_words if word not in question_words]
    return len(overlap) >= 2 and len(new_words) <= 3


def _vague_filler_count(answer):
    answer_lower = _normalize_text(answer).lower()
    vague_phrases = (
        'basically',
        'something like',
        'whatever',
        'i think',
        'kind of',
        'a bit more',
        'so much time',
        'different things',
        'different work',
        'good but not properly good',
        'working properly or not',
        'that is it',
        "that's it",
        'not in the face',
        'thinking more and more',
    )
    return sum(1 for phrase in vague_phrases if phrase in answer_lower)


def _directly_answers_question(question, answer, topic):
    question_lower = _normalize_text(question).lower()
    answer_lower = _normalize_text(answer).lower()

    if 'introduc' in question_lower and not any(item in question_lower for item in ('project', 'hands-on', 'experience')):
        return len(answer_lower.split()) >= 12

    focus_terms = _question_focus_terms(question)
    if focus_terms and not any(term in answer_lower for term in focus_terms):
        return False

    if any(item in question_lower for item in ('project', 'hands-on', 'experience')):
        topic_name = _normalize_text(topic).lower().replace(' developer', '')
        return (
            topic_name and topic_name in answer_lower
        ) or any(
            word in answer_lower
            for word in ('project', 'built', 'developed', 'implemented', 'dashboard', 'application', 'app', 'api')
        )

    return True


def _cap_score_for_answer_quality(score, question, answer, topic):
    score = int(max(0, min(100, score or 0)))
    found = _found_topic_keywords(answer, topic)
    topic_key = _topic_family(topic)

    expectation = _concept_expectation(question)
    answer_lower = _normalize_text(answer).lower()

    if _repeats_question_without_answer(question, answer):
        score = min(score, 15)

    if expectation:
        covered = [
            keyword
            for keyword in expectation['keywords']
            if keyword in answer_lower
        ]
        if not covered:
            score = min(score, 24)
        elif len(covered) == 1:
            score = min(score, 39)
        elif len(covered) == 2:
            score = min(score, 55)

    if not _directly_answers_question(question, answer, topic):
        score = min(score, 25)

    if topic_key:
        if not found:
            score = min(score, 30)
        elif len(found) == 1:
            score = min(score, 39)
        elif len(found) == 2:
            score = min(score, 55)

    words = _normalize_text(answer).split()
    if len(words) < 22 and not _is_explicit_complete_short_answer(answer):
        score = min(score, 45)

    vague_count = _vague_filler_count(answer)
    if vague_count >= 2:
        score = min(score, 25)
    elif vague_count == 1:
        score = min(score, 39)

    return score


def _parse_json(content):
    try:
        return json.loads(content)
    except (TypeError, json.JSONDecodeError):
        pass

    match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', str(content or ''))
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    match = re.search(r'\{[\s\S]*\}', str(content or ''))
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    return {}


def _fallback_validation(question, answer, topic):
    expectation = _concept_expectation(question)
    if not _is_complete_answer(answer):
        return {
            'matched': False,
            'score': 0,
            'feedback': 'The answer is incomplete. Finish the answer with enough context before it can be evaluated.',
            'missing_keywords': [],
            'strengths': [],
            'ideal_answer': expectation.get('ideal_answer', '') if expectation else '',
            'service_used': 'fallback_incomplete',
            'timed_out': False,
        }

    topic_key = _topic_family(topic)
    expected = TOPIC_KEYWORDS.get(topic_key, [])
    answer_lower = answer.lower()
    found = [item for item in expected if item in answer_lower]
    missing = [item for item in expected if item not in answer_lower][:5]
    if expectation:
        missing = _unique(expectation.get('missing', []) + missing, limit=6)
    word_count = len(answer.split())
    keyword_score = int((len(found) / len(expected)) * 100) if expected else 55
    length_score = min(100, int((word_count / 45) * 100))
    score = round((keyword_score * 0.55) + (length_score * 0.45))

    if word_count < 8:
        score = min(score, 25)

    if not _is_topic_related(question, answer, topic):
        score = min(score, 30)
        missing = (expected[:5] or missing)

    score = _cap_score_for_answer_quality(score, question, answer, topic)
    matched = score >= PASSING_SCORE

    return {
        'matched': matched,
        'score': score,
        'feedback': (
            'Correct answer. Add one concrete example to make it stronger.'
            if matched
            else (
                'Partial answer. It has some correct direction, but needs key concepts and a clearer example.'
                if score >= PARTIAL_SCORE
                else 'The answer needs more technical detail and a clearer example.'
            )
        ),
        'missing_keywords': missing,
        'strengths': found[:4] if score >= PARTIAL_SCORE else [],
        'ideal_answer': expectation.get('ideal_answer', '') if expectation else '',
        'service_used': 'fallback',
        'timed_out': False,
    }


def validate_interview_turn(question, answer, topic='', sequence=1):
    question = _normalize_text(question)
    answer = _normalize_text(answer)
    topic = _normalize_text(topic)
    expectation = _concept_expectation(question)

    if not _is_complete_answer(answer):
        return {
            'matched': False,
            'score': 0,
            'feedback': 'The answer is incomplete. Finish the answer with enough context before it can be evaluated.',
            'missing_keywords': [],
            'strengths': [],
            'ideal_answer': expectation.get('ideal_answer', '') if expectation else '',
            'service_used': 'none',
            'timed_out': False,
        }

    if not _is_topic_related(question, answer, topic):
        return {
            'matched': False,
            'score': 0,
            'feedback': 'The answer does not clearly relate to the selected interview topic.',
            'missing_keywords': TOPIC_KEYWORDS.get(_topic_family(topic), [])[:5],
            'strengths': [],
            'ideal_answer': expectation.get('ideal_answer', '') if expectation else '',
            'service_used': 'topic_filter',
            'timed_out': False,
        }

    api_key = _settings().groq_api_key.strip()
    if not Groq or not api_key:
        return _fallback_validation(question, answer, topic)

    topic_rule = (
        'For Java Developer, validate strictly against Java language, OOP, collections, exceptions, JVM, threading, '
        'Spring/backend concepts when relevant. Do not give credit for unrelated frontend-only answers.'
        if 'java' in topic.lower()
        else f'Validate strictly for the selected topic: {topic or "general software interview"}.'
    )

    prompt = f"""Evaluate this mock interview answer.

Topic: {topic or 'General'}
Question {sequence}: {question}
Candidate answer: {answer}

{topic_rule}

Return only valid JSON with this exact shape:
{{
  "matched": true/false,
  "score": 0-100,
  "feedback": "one strict concise sentence explaining why this score was given",
  "ideal_answer": "short correct answer or expected points for this question",
  "missing_keywords": ["important missing concept"],
  "strengths": ["covered strength"]
}}

Use matched=true only when the answer is complete, directly answers the question, is technically reasonable, and score is {PASSING_SCORE}+.
Scoring rubric:
- 0-10: nonsense, fake answer, repeated question, unrelated words, or no technical meaning.
- 11-24: mentions a few topic words but does not answer the question.
- 25-39: weak attempt with vague explanation and no key concept.
- 40-59: partial/half answer; some correct direction but missing key concepts, examples, or sequence.
- 60-79: mostly correct answer with minor gaps.
- 80-100: strong, specific, technically accurate answer with clear example.
Repeating the question cannot score above 15.
Vague filler answers cannot score above 25.
Topic-word-only answers cannot score above 30.
Do not give 40+ just because the answer mentions the topic name. It must directly answer the question.
If the answer is 40-59, return matched=false because it is only partial.
If the candidate answer is incomplete, vague, or not related to the selected topic, return matched=false even if it contains a few keywords."""

    try:
        timeout = _settings().groq_turn_validation_timeout_seconds
        client = Groq(api_key=api_key, timeout=timeout)
        response = client.chat.completions.create(
            model=_settings().groq_model,
            messages=[
                {
                    'role': 'system',
                    'content': 'You are a strict senior technical interviewer. Respond only with JSON.',
                },
                {'role': 'user', 'content': prompt},
            ],
            temperature=0.2,
            max_tokens=450,
        )
        parsed = _parse_json(response.choices[0].message.content)
    except Exception as error:
        fallback = _fallback_validation(question, answer, topic)
        timed_out = _is_timeout_exception(error)
        fallback['service_used'] = 'fallback_timeout' if timed_out else 'fallback_error'
        fallback['timed_out'] = timed_out
        return fallback

    score = _cap_score_for_answer_quality(
        int(max(0, min(100, parsed.get('score') or 0))),
        question,
        answer,
        topic,
    )
    matched = bool(parsed.get('matched')) and score >= PASSING_SCORE
    parsed_missing = parsed.get('missing_keywords') if isinstance(parsed.get('missing_keywords'), list) else []
    if expectation:
        parsed_missing = _unique(expectation.get('missing', []) + parsed_missing, limit=8)
    return {
        'matched': matched,
        'score': score,
        'feedback': _normalize_text(parsed.get('feedback'))[:600]
        or ('Good answer.' if matched else 'Add more technical depth.'),
        'missing_keywords': parsed_missing,
        'strengths': parsed.get('strengths') if score >= PARTIAL_SCORE and isinstance(parsed.get('strengths'), list) else [],
        'ideal_answer': _normalize_text(parsed.get('ideal_answer'))[:1000]
        or (expectation.get('ideal_answer', '') if expectation else ''),
        'service_used': 'groq',
        'timed_out': False,
    }


def _unique(items, limit=8):
    values = []
    for item in items:
        text = _normalize_text(item)
        if text and text not in values:
            values.append(text)
        if len(values) >= limit:
            break
    return values


def _marks_for_turn(turn):
    score = int(max(0, min(100, getattr(turn, 'score', 0) or 0)))
    return round(score / 10, 1)


def validate_interview_session_turns(db, session):
    """Strictly validate saved answers after the live interview ends."""
    from app.db.models.interview_turn import InterviewTurn

    turns = list(session.turns)
    for turn in turns:
        answer = _normalize_text(getattr(turn, "answer_text", ""))
        if not answer:
            turn.status = "pending"
            turn.matched = False
            turn.score = 0
            turn.feedback = ""
            turn.missing_keywords = []
            turn.strengths = []
            turn.raw_validation = {}
            continue

        validation = validate_interview_turn(
            question=getattr(turn, "question_text", ""),
            answer=answer,
            topic=getattr(turn, "topic", "") or getattr(session, "interview_topic", ""),
            sequence=getattr(turn, "sequence", 1),
        )
        score = int(max(0, min(100, validation.get("score") or 0)))
        matched = bool(validation.get("matched")) and score >= PASSING_SCORE
        validation["matched"] = matched
        validation["score"] = score
        validation["result_label"] = (
            "Correct"
            if matched
            else ("Partial" if score >= PARTIAL_SCORE else "Incorrect")
        )

        turn.status = "matched" if matched else "needs_improvement"
        turn.matched = matched
        turn.score = score
        turn.feedback = validation.get("feedback", "")
        turn.missing_keywords = validation.get("missing_keywords") or []
        turn.strengths = validation.get("strengths") or []
        turn.raw_validation = validation

    db.commit()
    for turn in turns:
        db.refresh(turn)

    total_marks = len(turns) * 10
    marks_gained = round(sum(_marks_for_turn(turn) for turn in turns), 1)
    answered_count = len(
        [turn for turn in turns if _normalize_text(getattr(turn, "answer_text", ""))]
    )
    correct_count = len([turn for turn in turns if bool(getattr(turn, "matched", False))])
    average_score = round((marks_gained / total_marks) * 100) if total_marks else 0
    return {
        "turns": turns,
        "total_questions": len(turns),
        "answered_questions": answered_count,
        "correct_answers": correct_count,
        "marks_gained": marks_gained,
        "total_marks": total_marks,
        "average_score": average_score,
    }


def _fallback_session_review(turns, topic='', duration_seconds=0):
    turns = list(turns or [])
    answered = [turn for turn in turns if _normalize_text(getattr(turn, 'answer_text', ''))]
    technical_turns = [
        turn
        for turn in turns
        if int(getattr(turn, 'sequence', 0) or 0) > INTRO_CONTEXT_QUESTION_COUNT
    ]
    technical_answered = [
        turn
        for turn in technical_turns
        if _normalize_text(getattr(turn, 'answer_text', ''))
    ]
    correct = [turn for turn in answered if bool(getattr(turn, 'matched', False))]
    total_questions = len(turns)
    answered_count = len(answered)
    technical_questions = len(technical_turns)
    technical_answered_count = len(technical_answered)
    correct_count = len(correct)
    total_marks = total_questions * 10
    marks_gained = round(sum(_marks_for_turn(turn) for turn in turns), 1)
    average_score = round((marks_gained / total_marks) * 100) if total_marks else 0

    missed_topics = _unique(
        item
        for turn in turns
        for item in (getattr(turn, 'missing_keywords', None) or [])
    )
    strengths = _unique(
        item
        for turn in correct
        for item in (getattr(turn, 'strengths', None) or [])
    )
    weak_questions = [
        {
            'sequence': turn.sequence,
            'question': _normalize_text(getattr(turn, 'question_text', ''))[:300],
            'score': getattr(turn, 'score', 0) or 0,
            'reason': _normalize_text(getattr(turn, 'feedback', 'Needs more technical depth.')),
        }
        for turn in turns
        if not getattr(turn, 'matched', False)
    ][:8]

    if technical_answered_count < REQUIRED_TECHNICAL_QUESTIONS:
        review_status = 'not_completed'
        performance_level = 'Interview Review Not Completed'
        overall_review = (
            f'Interview Review Not Completed. You answered only {technical_answered_count} '
            f'of {REQUIRED_TECHNICAL_QUESTIONS} required technical question(s), so a full '
            'review cannot be generated. Intro and project-context answers do not count '
            'toward the technical-question minimum.'
        )
    elif total_questions >= 8 and correct_count <= max(2, total_questions // 4):
        review_status = 'needs_major_improvement'
        performance_level = 'Needs Major Improvement'
        overall_review = (
            f'You need to improve a lot. Out of {total_questions} questions, only '
            f'{correct_count} were answered correctly. Revise the missed topics and '
            'practice explaining answers with definitions, examples, and project context.'
        )
    elif average_score < 50:
        review_status = 'needs_major_improvement'
        performance_level = 'Needs Major Improvement'
        overall_review = (
            'This was a weak attempt. Your answers need clearer technical depth, '
            'better examples, and stronger command of the selected topic.'
        )
    else:
        review_status = 'completed'
        performance_level = 'Completed Review'
        overall_review = (
            'Good attempt. Continue improving by adding concrete examples, sharper '
            'technical keywords, and clearer explanation structure.'
        )

    action_items = [
        f'Revise {item} and explain it with one practical example.'
        for item in missed_topics[:5]
    ] or [
        'Practice longer answers with definition, use case, example, and trade-off.',
        f'Attempt at least {REQUIRED_TECHNICAL_QUESTIONS} complete technical answers in the next session.',
    ]

    return {
        'review_status': review_status,
        'overall_review': overall_review,
        'performance_level': performance_level,
        'strengths': strengths or ['Continue practicing to build clear technical strengths.'],
        'areas_to_improve': _unique(
            [item.get('reason', '') for item in weak_questions] + action_items,
            limit=8,
        ),
        'missed_topics': missed_topics,
        'communication_notes': [
            'Answer one question at a time with a clear beginning and end.',
            'Use a 3-part format: concept, example, and project usage.',
            'Avoid one-word answers; explain the reason behind your answer.',
        ],
        'technical_gaps': missed_topics or ['More topic-specific technical detail is needed.'],
        'action_items': action_items,
        'weak_questions': weak_questions,
        'marks_summary': {
            'total_questions': total_questions,
            'answered_questions': answered_count,
            'intro_context_questions': min(total_questions, INTRO_CONTEXT_QUESTION_COUNT),
            'required_technical_questions': REQUIRED_TECHNICAL_QUESTIONS,
            'technical_questions': technical_questions,
            'technical_questions_answered': technical_answered_count,
            'correct_answers': correct_count,
            'marks_gained': marks_gained,
            'total_marks': total_marks,
            'average_score': average_score,
            'duration_seconds': duration_seconds,
        },
        'service_used': 'fallback',
        'timed_out': False,
    }


def generate_interview_session_review(turns, topic='', duration_seconds=0):
    turns = list(turns or [])
    fallback = _fallback_session_review(turns, topic=topic, duration_seconds=duration_seconds)

    if fallback['review_status'] == 'not_completed':
        return fallback

    api_key = getattr(settings, 'GROQ_API_KEY', '') or os.environ.get('GROQ_API_KEY', '')
    if not Groq or not api_key:
        return fallback

    compact_turns = [
        {
            'sequence': turn.sequence,
            'question': _normalize_text(getattr(turn, 'question_text', '')),
            'answer': _normalize_text(getattr(turn, 'answer_text', '')),
            'score': getattr(turn, 'score', 0) or 0,
            'matched': bool(getattr(turn, 'matched', False)),
            'feedback': _normalize_text(getattr(turn, 'feedback', '')),
            'missing_keywords': getattr(turn, 'missing_keywords', None) or [],
            'strengths': getattr(turn, 'strengths', None) or [],
        }
        for turn in turns
    ]
    prompt = f"""Create a final AI mock interview review from these saved turns.

Topic: {topic or 'General'}
Marks summary: {json.dumps(fallback['marks_summary'])}
Turns: {json.dumps(compact_turns)[:12000]}

Rules:
- If performance is low, be direct and strict. Say the student needs major improvement.
- Clearly list missed topics, weak answers, areas to improve, communication notes, technical gaps, and action items.
- Do not invent correct answers the student did not give.
- Return only valid JSON with this exact shape:
{{
  "overall_review": "clear review paragraph",
  "performance_level": "Completed Review or Needs Major Improvement",
  "strengths": ["point"],
  "areas_to_improve": ["point"],
  "missed_topics": ["topic"],
  "communication_notes": ["point"],
  "technical_gaps": ["gap"],
  "action_items": ["action"],
  "harsh_feedback_if_low_score": "direct feedback when low score"
}}"""

    try:
        timeout = _settings().groq_session_review_timeout_seconds
        client = Groq(api_key=api_key, timeout=timeout)
        response = client.chat.completions.create(
            model=_settings().groq_model,
            messages=[
                {
                    'role': 'system',
                    'content': 'You are a strict senior technical interviewer. Return only JSON.',
                },
                {'role': 'user', 'content': prompt},
            ],
            temperature=0.25,
            max_tokens=1000,
        )
        parsed = _parse_json(response.choices[0].message.content)
    except Exception as error:
        fallback['service_used'] = 'fallback_timeout' if _is_timeout_exception(error) else 'fallback_error'
        fallback['timed_out'] = _is_timeout_exception(error)
        return fallback

    if not parsed:
        return fallback

    review_status = (
        'needs_major_improvement'
        if fallback['review_status'] == 'needs_major_improvement'
        else 'completed'
    )
    overall_review = _normalize_text(parsed.get('overall_review')) or fallback['overall_review']
    harsh = _normalize_text(parsed.get('harsh_feedback_if_low_score'))
    if review_status == 'needs_major_improvement' and harsh:
        overall_review = harsh

    return {
        **fallback,
        'review_status': review_status,
        'overall_review': overall_review,
        'performance_level': _normalize_text(parsed.get('performance_level')) or fallback['performance_level'],
        'strengths': parsed.get('strengths') if isinstance(parsed.get('strengths'), list) else fallback['strengths'],
        'areas_to_improve': parsed.get('areas_to_improve') if isinstance(parsed.get('areas_to_improve'), list) else fallback['areas_to_improve'],
        'missed_topics': parsed.get('missed_topics') if isinstance(parsed.get('missed_topics'), list) else fallback['missed_topics'],
        'communication_notes': parsed.get('communication_notes') if isinstance(parsed.get('communication_notes'), list) else fallback['communication_notes'],
        'technical_gaps': parsed.get('technical_gaps') if isinstance(parsed.get('technical_gaps'), list) else fallback['technical_gaps'],
        'action_items': parsed.get('action_items') if isinstance(parsed.get('action_items'), list) else fallback['action_items'],
        'harsh_feedback_if_low_score': harsh,
        'service_used': 'groq',
        'timed_out': False,
    }
