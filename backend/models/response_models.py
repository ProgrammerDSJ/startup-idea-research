from pydantic import BaseModel

class IdeaResponse(BaseModel):
    originality_score: int
    competition_level: str
    risk_level: str
    analysis: str
    competitors: list[str]