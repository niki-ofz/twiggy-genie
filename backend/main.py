
import os
import psycopg
import contextlib
from backend.mcp_tools import mcp, mcp_app
from dotenv import load_dotenv
from fastapi import FastAPI
from pathlib import Path
from fastapi.responses import FileResponse

load_dotenv()

app = FastAPI(title="Twiggy Genie API")
@contextlib.asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield

app = FastAPI(lifespan=lifespan)



from backend.eval import router as eval_router
app.include_router(eval_router)


@app.get("/health")
def health():
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute("SELECT 1")
    @app.api_route("/health", methods=["GET", "HEAD"])
    

    return {
        "status": "ok",
        "db": "connected"
    }


from backend.search import router as search_router
app.include_router(search_router)


from backend.cart import router as cart_router
app.include_router(cart_router)

from backend.auth import router as auth_router
app.include_router(auth_router)

from backend.chat import router as chat_router
app.include_router(chat_router)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).resolve().parent.parent / "web" / "index.html")

app.mount("/", mcp_app)