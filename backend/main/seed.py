import json, os
import psycopg
from dotenv import load_dotenv

load_dotenv()

def load(name):
    with open(f"data/{name}.json", encoding="utf-8") as f:
        return json.load(f)

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS dishes, restaurants CASCADE")
    cur.execute("""
        CREATE TABLE restaurants (
            id TEXT PRIMARY KEY, name TEXT, city TEXT, cuisine TEXT,
            description TEXT, lat FLOAT, lng FLOAT, rating FLOAT,
            open_hours TEXT, is_open BOOLEAN, price_band INT)
    """)
    cur.execute("""
        CREATE TABLE dishes (
            id TEXT PRIMARY KEY, restaurant_id TEXT REFERENCES restaurants(id),
            name TEXT, veg_type TEXT, jain_friendly BOOLEAN, spice_level INT,
            allergens TEXT[], price NUMERIC, prep_minutes INT, rating FLOAT)
    """)

    r_cols = "id name city cuisine description lat lng rating open_hours is_open price_band".split()
    d_cols = "id restaurant_id name veg_type jain_friendly spice_level allergens price prep_minutes rating".split()

    for table, cols in [("restaurants", r_cols), ("dishes", d_cols)]:
        rows = []
        for item in load(table):
            rows.append([json.dumps(item[c]) if isinstance(item[c], dict) else item[c] for c in cols])
        marks = ", ".join(["%s"] * len(cols))
        cur.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({marks})", rows)
        print(table, len(rows))

        