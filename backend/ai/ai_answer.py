import os
import json
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

# We use Gemini Flash — it's free, fast, and more than capable for this
model = genai.GenerativeModel("gemini-2.5-flash")


def build_prompt(repo_name: str, question: str, context: dict) -> str:
    """
    Builds the prompt we send to Gemini.
    The prompt contains:
    1. The role we want Gemini to play
    2. The graph data we retrieved from Neo4j
    3. The user's actual question
    """

    graph_data_str = json.dumps(context["graph_data"], indent=2)

    prompt = f"""You are DevGraph, an expert AI assistant that helps developers understand codebases.

You have been given structured data extracted from a knowledge graph of the '{repo_name}' repository.
This data contains real information about the codebase: files, functions, classes, imports, and their relationships.

KNOWLEDGE GRAPH DATA:
{graph_data_str}

Based ONLY on the knowledge graph data above, answer the following question clearly and helpfully.
- Be specific — mention actual file names, function names, and class names from the data
- If the data doesn't contain enough information to fully answer, say so honestly
- Format your answer in clear sections if it's complex
- Don't make up information that isn't in the graph data

QUESTION: {question}

ANSWER:"""

    return prompt


def get_ai_answer(repo_name: str, question: str, context: dict) -> str:
    """
    Sends the question + graph context to Gemini and returns the answer.
    """
    prompt = build_prompt(repo_name, question, context)

    try:
        response = model.generate_content(prompt)
        return response.text

    except Exception as e:
        return f"AI answering failed: {str(e)}"