import hashlib, hmac, os, secrets
from typing import Literal
import psycopg
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from backend.search import current_user, db , normalize_allergens

router = APIRouter()
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]

class SignupIn(BaseModel):
    email: str
    password: str = Field(min_length=8)
    diet: Diet
    allergens: list[str] = []
    city: str
    budget: int = 500
    address: str = ""

class LoginIn(BaseModel):
    email: str
    password: str

class ProfileUpdate(BaseModel):
    diet: Diet | None = None
    allergens: list[str] | None = None
    city: str | None = None
    budget: int | None = None
    address: str | None = None

def hash_password(password):
    salt = os.urandom(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return salt.hex() + ":" + h.hex()

def check_password(password, stored):
    salt_hex, h_hex = stored.split(":")
    h = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
    return hmac.compare_digest(h.hex(), h_hex)

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

@router.post("/api/auth/signup")
def signup(p: SignupIn):
    email = p.email.strip().lower()
    if "@" not in email:
        raise HTTPException(400, "Invalid email")
    token = secrets.token_urlsafe(32)
    try:
        with db() as conn:
            conn.execute(
                "INSERT INTO users (email, password_hash, diet, allergens, city, budget, address, token_hash) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (email, hash_password(p.password), p.diet,
                 normalize_allergens(p.allergens), p.city, p.budget, p.address,
                 token_hash(token)))
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Email already registered")
    return {"token": token}

@router.post("/api/auth/login")
def login(p: LoginIn):
    email = p.email.strip().lower()
    with db() as conn:
        user = conn.execute("SELECT id, password_hash FROM users WHERE lower(email)=%s",
                            (email,)).fetchone()
        if not user or not user["password_hash"] or not check_password(p.password, user["password_hash"]):
            raise HTTPException(401, "Wrong email or password")
        token = secrets.token_urlsafe(32)
        conn.execute("UPDATE users SET token_hash=%s WHERE id=%s", (token_hash(token), user["id"]))
    return {"token": token}

@router.get("/api/me")
def get_me(user=Depends(current_user)):
    return {k: user[k] for k in ("email", "diet", "allergens", "city", "budget", "address")}

@router.put("/api/me")
def update_me(p: ProfileUpdate, user=Depends(current_user)):
    updates = p.model_dump(exclude_none=True)
    if "allergens" in updates:
        updates["allergens"] = normalize_allergens(updates["allergens"])
    if updates:
        sets = ", ".join(f"{k}=%s" for k in updates)
        with db() as conn:
            conn.execute(f"UPDATE users SET {sets} WHERE id=%s", (*updates.values(), user["id"]))
    return get_me({**user, **updates})

if __name__ == "__main__":
    load_dotenv()
    with db() as conn:
        conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS email TEXT, "
                     "ADD COLUMN IF NOT EXISTS password_hash TEXT, "
                     "ADD COLUMN IF NOT EXISTS address TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_email_key ON users (lower(email))")
    print("auth columns ready")