
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection


def register_user(full_name, email, password):
    full_name = full_name.strip()
    email = email.strip().lower()

    if not full_name or not email or not password:
        raise ValueError("All fields are required.")

    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")

    connection = get_db_connection()
    if connection is None:
        raise RuntimeError("Database connection failed.")

    cursor = connection.cursor()

    try:
        cursor.execute(
            "SELECT user_id FROM users WHERE email = %s",
            (email,)
        )

        if cursor.fetchone():
            raise ValueError("Email is already registered.")

        password_hash = generate_password_hash(password)

        cursor.execute(
            """
            INSERT INTO users (full_name, email, password_hash)
            VALUES (%s, %s, %s)
            """,
            (full_name, email, password_hash)
        )

        user_id = cursor.lastrowid

        cursor.execute(
            """
            INSERT INTO accounts (user_id, balance, currency_code)
            VALUES (%s, %s, %s)
            """,
            (user_id, 100000.00, "INR")
        )

        connection.commit()

        return {
            "user_id": user_id,
            "full_name": full_name,
            "email": email
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


def login_user(email, password):
    email = email.strip().lower()

    connection = get_db_connection()
    if connection is None:
        raise RuntimeError("Database connection failed.")

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT user_id, full_name, email, password_hash
            FROM users
            WHERE email = %s
            """,
            (email,)
        )

        user = cursor.fetchone()

        if not user or not check_password_hash(
            user["password_hash"], password
        ):
            raise ValueError("Invalid email or password.")

        return {
            "user_id": user["user_id"],
            "full_name": user["full_name"],
            "email": user["email"]
        }

    finally:
        cursor.close()
        connection.close()
