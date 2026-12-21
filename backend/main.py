
import os
import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI

load_dotenv()

app = FastAPI(title="Twiggy Genie API")

from backend.eval import router as eval_router
app.include_router(eval_router)


@app.get("/health")
def health():
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute("SELECT 1")

    return {
        "status": "ok",
        "db": "connected"
    }


from backend.search import router as search_router
app.include_router(search_router)


from backend.cart import router as cart_router
app.include_router(cart_router)