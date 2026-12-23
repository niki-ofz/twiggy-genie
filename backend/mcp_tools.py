import contextvars, hashlib
from fastapi import HTTPException
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel
from backend import cart as cart_api
from backend.search import db, search_dishes

current_user = contextvars.ContextVar("current_user")

class DishOut(BaseModel):
    id: str
    name: str
    price: float
    spice_level: int
    prep_minutes: int
    eta_minutes: int | None = None

class RestaurantOut(BaseModel):
    id: str
    name: str
    rating: float
    dishes: list[DishOut]

class SearchOut(BaseModel):
    restaurants: list[RestaurantOut]

class MenuOut(BaseModel):
    restaurant: str
    is_open: bool
    dishes: list[DishOut]
    hidden_for_your_safety: int

class CartItem(BaseModel):
    dish_id: str
    name: str
    quantity: int
    price: float

class CartOut(BaseModel):
    items: list[CartItem]
    total: float

class PreviewOut(CartOut):
    confirmation_id: str
    needs_extra_confirmation: bool

class OrderOut(BaseModel):
    order_id: str
    status: str
    total: float | None = None

mcp = FastMCP(
    "Twiggy", stateless_http=True, json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)

def me():
    user = current_user.get(None)
    if not user:
        raise ValueError("Not authenticated")
    return user

def run(fn, *args):
    try:
        return fn(*args)
    except HTTPException as e:
        raise ValueError(e.detail)

@mcp.tool()
def search_restaurants(query: str = "", cuisine: str = "", max_price: int | None = None,
                       min_rating: float = 0, max_eta_minutes: int | None = None,
                       min_spice_level: int = 0, max_spice_level: int = 5) -> SearchOut:
    """Find open restaurants in the user's city with dishes that match their diet and allergens.
    `query` matches dish names only (for example "biryani"), never put words like "spicy" in it.
    Spice level is 1 (mild) to 5 (very hot): for "spicy" use min_spice_level=3, for "mild" max_spice_level=2.
    Prices are in rupees."""
    dishes = search_dishes(me(), query, cuisine, max_price, min_rating, max_eta_minutes,
                           min_spice_level, max_spice_level)
    grouped = {}
    for d in dishes:
        g = grouped.setdefault(d["restaurant_id"], {"id": d["restaurant_id"],
                               "name": d["restaurant"], "rating": d["rating"], "dishes": []})
        if len(g["dishes"]) < 3:
            g["dishes"].append(d)
    return SearchOut(restaurants=list(grouped.values()))

@mcp.tool()
def get_menu(restaurant_id: str) -> MenuOut:
    """Menu of one restaurant. Dishes unsafe for the user's allergens or diet are hidden."""
    user = me()
    with db() as conn:
        r = conn.execute("SELECT name, is_open, city FROM restaurants WHERE id=%s",
                         (restaurant_id,)).fetchone()
        if not r:
            raise ValueError("Restaurant not found")
        if r["city"].lower() != user["city"].lower():
            raise ValueError("Restaurant is not in your city")
        rows = conn.execute("""SELECT id, name, price, spice_level, prep_minutes, veg_type,
            jain_friendly, allergens FROM dishes WHERE restaurant_id=%s ORDER BY id""",
            (restaurant_id,)).fetchall()
    safe, hidden = [], 0
    for d in rows:
        try:
            cart_api.check_safe(user, {**d, "is_open": True, "city": r["city"]})
            safe.append(d)
        except HTTPException:
            hidden += 1
    return MenuOut(restaurant=r["name"], is_open=r["is_open"], dishes=safe,
                   hidden_for_your_safety=hidden)

@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1) -> CartOut:
    """Set a dish quantity in the cart. Quantity 0 removes it. One restaurant per cart."""
    return CartOut(**run(cart_api.add_to_cart, dish_id, quantity, me()))

@mcp.tool()
def view_cart() -> CartOut:
    """Show the current cart."""
    return CartOut(**run(cart_api.view_cart, me()))

@mcp.tool()
def preview_order() -> PreviewOut:
    """Show the final bill and get a confirmation_id valid for 10 minutes.
    Show this to the user and wait for an explicit yes before calling place_order."""
    return PreviewOut(**run(cart_api.preview_order, me()))

@mcp.tool()
def place_order(confirmation_id: str, confirm_large: bool = False) -> OrderOut:
    """Place the order. Needs the confirmation_id from preview_order after the user said yes.
    Set confirm_large=true only if the total is above Rs 2000 and the user confirmed again."""
    return OrderOut(**run(cart_api.place_order, confirmation_id, confirm_large, me()))

@mcp.tool()
def track_order(order_id: str) -> OrderOut:
    """Current status of an order."""
    return OrderOut(**run(cart_api.track_order, order_id, me()))

@mcp.tool()
def cancel_order(order_id: str) -> OrderOut:
    """Cancel an order. Only possible while PLACED or ACCEPTED."""
    return OrderOut(**run(cart_api.cancel_order, order_id, me()))

class BearerAuth:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        auth = dict(scope["headers"]).get(b"authorization", b"").decode()
        user = None
        if auth.lower().startswith("bearer "):
            token_hash = hashlib.sha256(auth[7:].strip().encode()).hexdigest()
            with db() as conn:
                user = conn.execute("SELECT * FROM users WHERE token_hash=%s",
                                    (token_hash,)).fetchone()
        if not user:
            await send({"type": "http.response.start", "status": 401,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"www-authenticate", b"Bearer")]})
            return await send({"type": "http.response.body",
                               "body": b'{"error":"Invalid or missing bearer token"}'})
        reset = current_user.set(user)
        try:
            await self.app(scope, receive, send)
        finally:
            current_user.reset(reset)

mcp_app = BearerAuth(mcp.streamable_http_app())