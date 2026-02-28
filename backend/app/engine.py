from app.parser import parse_idea
from app.search import search_competitors
from app.analyzer import analyze
from app.scorer import score
from app.formatter import format_output

def run_engine(idea: str):
    structured = parse_idea(idea)
    results = search_competitors(structured)
    analysis = analyze(idea, results)
    scoring = score(analysis)
    return format_output(analysis, scoring, results)