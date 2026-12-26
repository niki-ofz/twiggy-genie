import hashlib, math, os
import psycopg
from psycopg.rows import dict_row
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer
from psycopg_pool import ConnectionPool

router = APIRouter()
bearer = HTTPBearer()
DIETS = {"veg": ["veg"], "jain": ["veg"], "eggetarian": ["veg", "egg"],
         "nonveg": ["veg", "egg", "nonveg"]}

_GROUPS = {
    "peanut": ["peanut", "peanuts", "groundnut", "groundnuts"],
    "tree_nut": ["tree nut", "tree nuts", "tree_nut", "treenut", "almond", "almonds",
                 "cashew", "cashews", "walnut", "walnuts", "pistachio", "hazelnut", "pecan"],
    "dairy": ["dairy", "milk", "lactose", "cheese", "butter", "ghee", "curd"],
    "gluten": ["gluten", "wheat"],
    "soy": ["soy", "soya", "soybean", "soybeans"],
    "egg": ["egg", "eggs"],
    "shellfish": ["shellfish", "prawn", "prawns", "shrimp", "crab", "lobster"],
}
ALIASES = {w: [k] for k, ws in _GROUPS.items() for w in ws}
ALIASES.update({"nut": ["peanut", "tree_nut"], "nuts": ["peanut", "tree_nut"]})

def normalize_allergens(items):
    out = set()
    for raw in items or []:
        a = raw.strip().lower().replace("-", " ")
        if a:
            out.update(ALIASES.get(a, [a.replace(" ", "_")]))
    return sorted(out)

def db():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row)
_pool = None

def db():
    global _pool
    if _pool is None:
          _pool = ConnectionPool(
            os.environ["DATABASE_URL"], min_size=1, max_size=8, open=True,
            max_idle=120,  max_lifetime=600,
            check=ConnectionPool.check_connection,
            kwargs={"row_factory": dict_row})
    return _pool.connection()


def current_user(cred=Depends(bearer)):
    token_hash = hashlib.sha256(cred.credentials.encode()).hexdigest()
    with db() as conn:
        user = conn.execute("SELECT * FROM users WHERE token_hash = %s", (token_hash,)).fetchone()
    if not user:
        raise HTTPException(401, "Invalid token")
    return user

def search_dishes(user, query="", cuisine="", max_price=None, min_rating=0, max_eta=None,
                  min_spice=0, max_spice=5):
    sql = """
        SELECT d.id, d.name, d.price, d.spice_level, d.prep_minutes,
               r.id AS restaurant_id, r.name AS restaurant, r.lat, r.lng, r.rating
        FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id
        WHERE r.is_open AND lower(r.city) = lower(%s)
          AND d.veg_type = ANY(%s) AND (NOT %s OR d.jain_friendly)
          AND d.allergens IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM unnest(d.allergens) a WHERE lower(a) = ANY(%s))
           AND (d.name ILIKE %s OR r.name ILIKE %s) AND r.cuisine ILIKE %s       
          AND d.price <= %s AND r.rating >= %s
          AND d.spice_level BETWEEN %s AND %s
        ORDER BY r.rating DESC, d.price
    """
    price_limit = user["budget"] if max_price is None else max_price
    with db() as conn:
        centre = conn.execute(
            "SELECT avg(lat) AS lat, avg(lng) AS lng FROM restaurants WHERE lower(city) = lower(%s)",
            (user["city"],)).fetchone()
        rows = conn.execute(sql, (
            user["city"], DIETS[user["diet"]], user["diet"] == "jain", user["allergens"],
        f"%{query}%", f"%{query}%", f"%{cuisine}%", price_limit, min_rating, min_spice, max_spice)).fetchall()

    results = []
    for row in rows:
        lat, lng = row.pop("lat"), row.pop("lng")
        km = math.hypot(lat - centre["lat"], (lng - centre["lng"]) * math.cos(math.radians(lat))) * 111
        row["eta_minutes"] = row["prep_minutes"] + round(km * 3)
        if max_eta is None or row["eta_minutes"] <= max_eta:
            results.append(row)
    return results[:20]

@router.get("/api/search")
def search(query: str = "", cuisine: str = "", max_price: int | None = None,
           min_rating: float = 0, max_eta: int | None = None, user=Depends(current_user)):
    return search_dishes(user, query, cuisine, max_price, min_rating, max_eta)