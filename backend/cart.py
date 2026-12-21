import json, os, secrets
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException
from backend.search import DIETS, current_user, db

router = APIRouter()

TABLES = [
    "CREATE TABLE IF NOT EXISTS cart_lines (user_id TEXT, dish_id TEXT, quantity INT, PRIMARY KEY (user_id, dish_id))",
    "CREATE TABLE IF NOT EXISTS confirmations (id TEXT PRIMARY KEY, user_id TEXT, snapshot TEXT, expires_at TIMESTAMPTZ)",
    "CREATE TABLE IF NOT EXISTS food_orders (id TEXT PRIMARY KEY, user_id TEXT, items TEXT, total NUMERIC, cancelled BOOLEAN DEFAULT FALSE, created_at TIMESTAMPTZ DEFAULT now())",
]

def cart_rows(conn, user):
    return conn.execute("""
        SELECT d.id AS dish_id, d.name, d.price, d.veg_type, d.jain_friendly, d.allergens,
               c.quantity, r.id AS restaurant_id, r.is_open, r.city
        FROM cart_lines c JOIN dishes d ON d.id = c.dish_id
        JOIN restaurants r ON r.id = d.restaurant_id
        WHERE c.user_id = %s ORDER BY d.id""", (str(user["id"]),)).fetchall()

def check_safe(user, d):
    blocked = {a.lower() for a in user["allergens"]}
    if d["allergens"] is None or blocked & {a.lower() for a in d["allergens"]}:
        raise HTTPException(400, f"{d['name']}: allergen risk")
    if d["veg_type"] not in DIETS[user["diet"]] or (user["diet"] == "jain" and not d["jain_friendly"]):
        raise HTTPException(400, f"{d['name']}: does not match your diet")
    if not d["is_open"]:
        raise HTTPException(400, "Restaurant is closed")
    if d["city"].lower() != user["city"].lower():
        raise HTTPException(400, "Restaurant is not in your city")

def summary(rows):
    items = [{"dish_id": r["dish_id"], "name": r["name"], "quantity": r["quantity"],
              "price": float(r["price"])} for r in rows]
    return {"items": items, "total": sum(i["price"] * i["quantity"] for i in items)}

@router.post("/api/cart")
def add_to_cart(dish_id: str, quantity: int = 1, user=Depends(current_user)):
    uid = str(user["id"])
    with db() as conn:
        if quantity <= 0:
            conn.execute("DELETE FROM cart_lines WHERE user_id=%s AND dish_id=%s", (uid, dish_id))
            return summary(cart_rows(conn, user))
        dish = conn.execute("""SELECT d.*, r.is_open, r.city FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id WHERE d.id=%s""", (dish_id,)).fetchone()
        if not dish:
            raise HTTPException(404, "Dish not found")
        check_safe(user, dish)
        if any(r["restaurant_id"] != dish["restaurant_id"] for r in cart_rows(conn, user)):
            raise HTTPException(400, "Cart has items from another restaurant")
        conn.execute("""INSERT INTO cart_lines VALUES (%s,%s,%s)
            ON CONFLICT (user_id, dish_id) DO UPDATE SET quantity = EXCLUDED.quantity""",
            (uid, dish_id, quantity))
        return summary(cart_rows(conn, user))

@router.get("/api/cart")
def view_cart(user=Depends(current_user)):
    with db() as conn:
        return summary(cart_rows(conn, user))

@router.post("/api/orders/preview")
def preview_order(user=Depends(current_user)):
    with db() as conn:
        rows = cart_rows(conn, user)
        if not rows:
            raise HTTPException(400, "Cart is empty")
        for r in rows:
            check_safe(user, r)
        cart = summary(rows)
        cid = secrets.token_urlsafe(16)
        conn.execute("INSERT INTO confirmations VALUES (%s,%s,%s, now() + interval '10 minutes')",
                     (cid, str(user["id"]), json.dumps(cart)))
    return {**cart, "confirmation_id": cid, "needs_extra_confirmation": cart["total"] > 2000}

@router.post("/api/orders")
def place_order(confirmation_id: str, confirm_large: bool = False, user=Depends(current_user)):
    uid = str(user["id"])
    with db() as conn:
        saved = conn.execute("""DELETE FROM confirmations
            WHERE id=%s AND user_id=%s AND expires_at > now() RETURNING snapshot""",
            (confirmation_id, uid)).fetchone()
        if not saved:
            raise HTTPException(400, "Invalid or expired confirmation id")
        rows = cart_rows(conn, user)
        for r in rows:
            check_safe(user, r)
        cart = summary(rows)
        if json.dumps(cart) != saved["snapshot"]:
            raise HTTPException(400, "Cart changed. Preview again")
        if cart["total"] > 2000 and not confirm_large:
            raise HTTPException(400, "Above Rs 2000. Ask the user again")
        order_id = "O" + secrets.token_hex(6)
        conn.execute("INSERT INTO food_orders (id,user_id,items,total) VALUES (%s,%s,%s,%s)",
                     (order_id, uid, json.dumps(cart["items"]), cart["total"]))
        conn.execute("DELETE FROM cart_lines WHERE user_id=%s", (uid,))
    return {"order_id": order_id, "status": "PLACED", "total": cart["total"]}

@router.get("/api/orders/{order_id}")
def track_order(order_id: str, user=Depends(current_user)):
    with db() as conn:
        o = conn.execute("""SELECT cancelled, total, EXTRACT(EPOCH FROM now()-created_at)/60 AS mins
            FROM food_orders WHERE id=%s AND user_id=%s""", (order_id, str(user["id"]))).fetchone()
    if not o:
        raise HTTPException(404, "Order not found")
    steps = [(1, "PLACED"), (2, "ACCEPTED"), (5, "PREPARING"), (8, "OUT_FOR_DELIVERY")]
    status = "CANCELLED" if o["cancelled"] else next((s for t, s in steps if o["mins"] < t), "DELIVERED")
    return {"order_id": order_id, "status": status, "total": float(o["total"])}

@router.post("/api/orders/{order_id}/cancel")
def cancel_order(order_id: str, user=Depends(current_user)):
    if track_order(order_id, user)["status"] not in ("PLACED", "ACCEPTED"):
        raise HTTPException(400, "Too late to cancel")
    with db() as conn:
        conn.execute("UPDATE food_orders SET cancelled=TRUE WHERE id=%s AND user_id=%s",
                     (order_id, str(user["id"])))
    return {"order_id": order_id, "status": "CANCELLED"}

if __name__ == "__main__":
    load_dotenv()
    with db() as conn:
        for sql in TABLES:
            conn.execute(sql)
    print("tables ready")