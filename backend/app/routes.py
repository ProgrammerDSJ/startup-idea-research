from fastapi import APIRouter
from models.request_models import IdeaRequest
from app.engine import run_engine

router = APIRouter()

@router.post("/analyze")
def analyze_idea(data: IdeaRequest):
    return run_engine(data.idea)