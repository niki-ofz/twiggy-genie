
from database import get_db_connection

with get_db_connection() as conn:
    tables = conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = %s",
        ("public",)
    ).fetchall()

    print("Database tables:", tables)


    conn.execute("""
            CREATE TABLE IF NOT EXISTS restaurants (
                id SERIAL PRIMARY KEY,
                name VARCHAR(150) NOT NULL,
                city VARCHAR(100) NOT NULL,
                cuisine VARCHAR(100),
                rating DECIMAL(2,1) DEFAULT 0,
                delivery_time INTEGER DEFAULT 30,
                is_veg BOOLEAN DEFAULT FALSE,
                is_open BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)



    conn.execute("""
            CREATE TABLE IF NOT EXISTS dishes (
                id SERIAL PRIMARY KEY,
                restaurant_id INTEGER REFERENCES restaurants(id) ON DELETE CASCADE,
                name VARCHAR(150) NOT NULL,
                description TEXT,
                price DECIMAL(10,2) NOT NULL,
                is_veg BOOLEAN DEFAULT FALSE,
                allergens TEXT[] DEFAULT '{}',
                is_available BOOLEAN DEFAULT TRUE
            );
        """)

