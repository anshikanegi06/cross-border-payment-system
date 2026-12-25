
from database import get_db_connection

connection = get_db_connection()

if connection and connection.is_connected():
    print("SmartCross database connected successfully!")
    print("Database:", connection.database)
    connection.close()
else:
    print("Database connection failed. Check your settings.")
