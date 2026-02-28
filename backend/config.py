import os
from dotenv import load_dotenv

load_dotenv()

CLAUDE_KEY = os.getenv("CLAUDE_API_KEY")
SEARCH_KEY = os.getenv("SEARCH_API_KEY")