
from database import get_db_connection


def create_tables():
    with get_db_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                city VARCHAR(100) NOT NULL,
                diet VARCHAR(20) NOT NULL
                    CHECK (diet IN ('veg', 'jain', 'eggetarian', 'nonveg')),
                allergens TEXT[] DEFAULT '{}',
                budget INTEGER DEFAULT 500,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        conn.commit()

    print("Users table created successfully!")


if __name__ == "__main__":
    create_tables()
