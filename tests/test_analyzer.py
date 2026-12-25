import pytest

from backend.ai.query_analyzer import analyze_query


@pytest.mark.parametrize("q", [
    "what does app.py do", "what does app.py do?", "explain `Router.java`", "what is in main.go?",
    "tell me about lib.rs", "what does src/engine.cpp contain", "describe widget.tsx", "what does util.h do",
])
def test_file_questions_in_every_language_are_detected(q):
    assert analyze_query(q)["intent"] == "explain_file"


@pytest.mark.parametrize("q", ["how does routing work", "what does the Flask class depend on", "where is error handling done"])
def test_other_questions_are_not_mistaken_for_file_questions(q):
    assert analyze_query(q)["intent"] != "explain_file"
