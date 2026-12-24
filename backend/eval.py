import hashlib, os, secrets
from typing import Literal
import psycopg
from fastapi import APIRouter
from pydantic import BaseModel
from backend.search import normalize_allergens

router = APIRouter()

class Profile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = []
    city: str
    budget: int

@router.post("/api/eval/token")
def create_token(p: Profile):
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute(
            "INSERT INTO users (diet, allergens, city, budget, token_hash) "
            "VALUES (%s, %s, %s, %s, %s)",
            (p.diet,  normalize_allergens(p.allergens) , p.city, p.budget, token_hash),
        )
    return {"token": token}