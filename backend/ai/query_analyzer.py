import re

from backend.parsers.languages import EXTENSIONS

SOURCE_EXTENSIONS = tuple(EXTENSIONS)

def analyze_query(question: str) -> dict:
    """
    Figures out what kind of thing the user is asking about.
    This lets us choose the right graph query strategy.

    Returns a dict with:
    - intent: what kind of question is this
    - keywords: important words extracted from the question
    - entities: specific names mentioned (functions, classes, files)
    """

    question_lower = question.lower()
    keywords = _extract_keywords(question)
    entities = _extract_entities(question)

    # Check for file extensions explicitly — strongest possible signal
    # any supported source extension counts, and trailing punctuation ("app.py?") must not hide it
    has_file_mention = any(
        w.strip("?.,!;:\"'`()").lower().endswith(SOURCE_EXTENSIONS)
        for w in question.split()
    )

    if has_file_mention:
        intent = "explain_file"

    elif any(w in question_lower for w in ["depend", "import", "uses", "requires", "relies on"]):
        intent = "find_dependencies"

    elif any(w in question_lower for w in ["break", "impact", "affect", "if i change", "if i modify"]):
        intent = "impact_analysis"

    elif any(w in question_lower for w in ["where is", "where are", "which file", "which files", "locate"]):
        intent = "find_location"

    elif any(w in question_lower for w in ["inherit", "extends", "subclass", "base class"]):
        intent = "find_classes"

    elif any(w in question_lower for w in ["how does", "how do", "explain", "what is", "what does", "describe"]):
        intent = "explain_concept"

    elif any(w in question_lower for w in ["function", "functions", "method", "methods"]):
        intent = "find_functions"

    elif any(w in question_lower for w in ["class", "classes"]):
        intent = "find_classes"

    else:
        intent = "general"
    return {
        "intent": intent,
        "keywords": keywords,
        "entities": entities,
        "original_question": question
    }


def _extract_keywords(question: str) -> list[str]:
    """
    Pulls out meaningful words from the question.
    Removes common filler words (stop words).
    """
    stop_words = {
        "how", "does", "do", "what", "is", "are", "the", "a", "an",
        "in", "of", "to", "and", "or", "for", "this", "that", "it",
        "where", "which", "find", "me", "show", "tell", "explain",
        "i", "can", "you", "please", "about", "with", "all"
    }

    # Remove punctuation and split into words
    words = re.sub(r'[^\w\s]', '', question.lower()).split()

    # Keep only meaningful words longer than 2 characters
    return [w for w in words if w not in stop_words and len(w) > 2]


def _extract_entities(question: str) -> list[str]:
    """
    Extracts specific named things from the question.
    These are words that start with capital letters (likely class/function names)
    or words wrapped in backticks.
    """
    # Find backtick-wrapped names like `Flask` or `route()`
    backtick_names = re.findall(r'`([^`]+)`', question)

    # Find CamelCase words (likely class names)
    camel_case = re.findall(r'\b[A-Z][a-z]+[A-Z][a-zA-Z]*\b', question)

    # Find words that start with capital letters (but not at sentence start)
    # We look for capitals mid-sentence
    words = question.split()
    capitalized = [
        w.strip('.,?!') for i, w in enumerate(words)
        if i > 0 and w and w[0].isupper() and len(w) > 2
    ]

    all_entities = list(set(backtick_names + camel_case + capitalized))
    return all_entities