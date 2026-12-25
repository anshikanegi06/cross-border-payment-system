
from database import get_db_connection
from currency import convert_currency


def create_payment(user_id, amount, destination_currency):
    if amount <= 0 or amount > 100000:
        raise ValueError("Amount must be greater than zero and at most 100000 INR.")

    connection = get_db_connection()

    if connection is None:
        raise RuntimeError("Database connection failed.")

    cursor = connection.cursor(dictionary=True)

    try:
        # Lock the user's wallet while processing payment
        cursor.execute(
            """
            SELECT account_id, balance
            FROM accounts
            WHERE user_id = %s AND currency_code = 'INR'
            FOR UPDATE
            """,
            (user_id,)
        )

        account = cursor.fetchone()

        if account is None:
            raise ValueError("Wallet account not found.")

        quote = convert_currency(amount, destination_currency)

        source_amount = float(quote["source_amount"])
        fee = float(quote["fee"])
        total_deduction = source_amount + fee
        balance = float(account["balance"])

        if balance < total_deduction:
            raise ValueError(
                f"Insufficient wallet balance. "
                f"Available: INR {balance:.2f}, "
                f"Required: INR {total_deduction:.2f}."
            )

        # Create payment record
        cursor.execute(
            """
            INSERT INTO transactions
            (
                user_id, source_currency, destination_currency,
                source_amount, exchange_rate, fee_amount,
                converted_amount, status
            )
            VALUES (%s, 'INR', %s, %s, %s, %s, %s, 'PENDING')
            """,
            (
                user_id,
                quote["destination_currency"],
                quote["source_amount"],
                quote["exchange_rate"],
                quote["fee"],
                quote["converted_amount"]
            )
        )

        transaction_id = cursor.lastrowid

        # Create OS process record
        cursor.execute(
            """
            INSERT INTO process_logs
            (
                transaction_id, process_state,
                scheduling_algorithm, priority_level, burst_time
            )
            VALUES (%s, 'READY', 'FCFS', 3, 1)
            """,
            (transaction_id,)
        )

        # Deduct amount + fee from wallet
        cursor.execute(
            """
            UPDATE accounts
            SET balance = balance - %s
            WHERE account_id = %s AND balance >= %s
            """,
            (
                total_deduction,
                account["account_id"],
                total_deduction
            )
        )

        if cursor.rowcount != 1:
            raise ValueError("Payment failed: insufficient wallet balance.")

        connection.commit()

        return {
            "transaction_id": transaction_id,
            "status": "PENDING",
            "payment": quote,
            "wallet_balance": round(balance - total_deduction, 2),
            "total_deduction": round(total_deduction, 2),
            "message": "Simulated payment created and wallet updated."
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()
