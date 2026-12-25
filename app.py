from io import BytesIO
from flask import send_file
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
import os

from flask import Flask, jsonify, request, send_from_directory, session
from scheduler import schedule_processes
from payment import create_payment
from currency import convert_currency
from database import get_db_connection
from auth import register_user, login_user

app = Flask(__name__)

app.secret_key = os.environ.get("SMARTCROSS_SECRET_KEY") or os.urandom(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SMARTCROSS_HTTPS", "0") == "1",
    PERMANENT_SESSION_LIFETIME=1800
)

FRONTEND_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "frontend")
)


def error_response(message, status=400):
    return jsonify({"error": message}), status


def logged_in():
    return "user_id" in session


@app.route("/")
@app.route("/dashboard")
def home():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/health")
def health():
    return jsonify({"status": "success", "project": "SmartCross"})


# ---------------- REGISTER ----------------

@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    name = data.get("full_name")
    email = data.get("email")
    password = data.get("password")

    if not all(isinstance(v, str) for v in (name, email, password)):
        return error_response("Name, email and password are required.")

    try:
        user = register_user(name, email, password)

        session.clear()
        session["user_id"] = user["user_id"]
        session["full_name"] = user["full_name"]
        session["email"] = user["email"]
        session.permanent = True

        return jsonify({
            "message": "Registration successful",
            "user": user
        }), 201

    except ValueError as exc:
        return error_response(str(exc))

    except Exception:
        app.logger.exception("Registration failed")
        return error_response("Registration failed.", 500)


# ---------------- LOGIN ----------------
@app.route("/api/wallet", methods=["GET"])
def get_wallet():
    if "user_id" not in session:
        return jsonify({"error": "Please login first"}), 401

    connection = get_db_connection()
    if connection is None:
        return jsonify({"error": "Database connection failed"}), 500

    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT balance, currency_code
            FROM accounts
            WHERE user_id = %s AND currency_code = 'INR'
            """,
            (session["user_id"],)
        )
        wallet = cursor.fetchone()

        if wallet is None:
            return jsonify({"error": "Wallet not found"}), 404

        return jsonify({
            "balance": float(wallet["balance"]),
            "currency": wallet["currency_code"]
        })
    finally:
        cursor.close()
        connection.close()

@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = data.get("email")
    password = data.get("password")

    if not isinstance(email, str) or not isinstance(password, str):
        return error_response("Email and password are required.")

    try:
        user = login_user(email, password)

        session.clear()
        session["user_id"] = user["user_id"]
        session["full_name"] = user["full_name"]
        session["email"] = user["email"]
        session.permanent = True

        return jsonify({
            "message": "Login successful",
            "user": user
        })

    except ValueError:
        return error_response("Invalid email or password.", 401)

    except Exception:
        app.logger.exception("Login failed")
        return error_response("Login failed.", 500)


# ---------------- CURRENT USER ----------------

@app.route("/api/me", methods=["GET"])
def current_user():
    if not logged_in():
        return jsonify({"logged_in": False}), 401

    return jsonify({
        "logged_in": True,
        "user": {
            "user_id": session["user_id"],
            "full_name": session["full_name"],
            "email": session["email"]
        }
    })


# ---------------- LOGOUT ----------------

@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logout successful"})


# ---------------- CURRENCY CONVERSION PREVIEW ----------------

@app.route("/api/quote", methods=["POST"])
def quote():
    if not logged_in():
        return error_response("Please log in first.", 401)

    data = request.get_json(silent=True) or {}

    try:
        amount = float(data["amount"])
        currency = str(data["destination_currency"]).upper()

        if not 0 < amount <= 100000:
            return error_response(
                "Amount must be between ₹0.01 and ₹100000."
            )

        result = convert_currency(amount, currency)
        return jsonify({"quote": result, "simulation_only": True})

    except (KeyError, TypeError, ValueError) as exc:
        return error_response(str(exc))

    except Exception:
        app.logger.exception("Currency quote failed")
        return error_response(
            "Could not calculate conversion. Check the exchange rate.",
            500
        )


# ---------------- CREATE SIMULATED PAYMENT ----------------

@app.route("/api/payment", methods=["POST"])
def payment():
    if not logged_in():
        return error_response("Please log in first.", 401)

    data = request.get_json(silent=True) or {}

    try:
        amount = float(data["amount"])
        currency = str(data["destination_currency"]).upper()

        if not 0 < amount <= 100000:
            return error_response(
                "Amount must be between ₹0.01 and ₹100000."
            )

        result = create_payment(
            session["user_id"],
            amount,
            currency
        )

        return jsonify(result), 201

    except (KeyError, TypeError, ValueError) as exc:
        return error_response(str(exc))

    except Exception:
        app.logger.exception("Payment creation failed")
        return error_response("Payment request failed.", 500)


# ---------------- TRANSACTION HISTORY ----------------

@app.route("/api/transactions/<int:user_id>", methods=["GET"])
def transaction_history(user_id):
    if not logged_in():
        return error_response("Please log in first.", 401)

    if user_id != session["user_id"]:
        return error_response("Access denied.", 403)

    connection = get_db_connection()
    if connection is None:
        return error_response("Database connection failed.", 500)

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT transaction_id, source_currency,
                   destination_currency, source_amount,
                   exchange_rate, fee_amount, converted_amount,
                   status, created_at
            FROM transactions
            WHERE user_id = %s
            ORDER BY created_at DESC
            """,
            (session["user_id"],)
        )

        rows = cursor.fetchall()

        return jsonify({
            "user_id": session["user_id"],
            "count": len(rows),
            "transactions": rows
        })

    except Exception:
        app.logger.exception("Transaction history failed")
        return error_response("Could not fetch transaction history.", 500)

    finally:
        cursor.close()
        connection.close()


# ---------------- GENERAL OS SCHEDULER DEMO ----------------

@app.route("/api/schedule", methods=["POST"])
def run_scheduler():
    data = request.get_json(silent=True) or {}

    try:
        processes = data.get("processes", [])
        algorithm = str(data.get("algorithm", "FCFS")).upper()
        quantum = int(data.get("quantum", 2))

        if not isinstance(processes, list) or not processes:
            return error_response("Provide at least one process.")

        if len(processes) > 100:
            return error_response("Maximum 100 processes allowed.")

        for process in processes:
            if not isinstance(process, dict):
                return error_response("Each process must be an object.")

            process["process_id"] = str(process["process_id"])
            process["arrival_time"] = int(process["arrival_time"])
            process["burst_time"] = int(process["burst_time"])

            if "priority" in process:
                process["priority"] = int(process["priority"])

        results = schedule_processes(
            processes,
            algorithm=algorithm,
            quantum=quantum
        )

        connection = get_db_connection()
        if connection is None:
            return error_response("Database connection failed.", 500)

        cursor = connection.cursor()

        try:
            for result in results:
                original = next(
                    p for p in processes
                    if str(p["process_id"]) == str(result["process_id"])
                )

                cursor.execute(
                    """
                    INSERT INTO process_logs
                    (transaction_id, process_state, scheduling_algorithm,
                     priority_level, burst_time, arrival_time,
                     waiting_time, turnaround_time)
                    VALUES (NULL, 'COMPLETED', %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        algorithm,
                        original.get("priority", 3),
                        result["burst_time"],
                        result["arrival_time"],
                        result["waiting_time"],
                        result["turnaround_time"]
                    )
                )

            connection.commit()

        except Exception:
            connection.rollback()
            raise

        finally:
            cursor.close()
            connection.close()

        return jsonify({
            "algorithm": algorithm,
            "count": len(results),
            "results": results,
            "database_saved": True
        })

    except (KeyError, TypeError, ValueError) as exc:
        return error_response(str(exc))

    except Exception:
        app.logger.exception("Scheduler failed")
        return error_response("Scheduling failed.", 500)


# ---------------- SCHEDULE USER PAYMENT PROCESSES ----------------

@app.route("/api/schedule-payments", methods=["POST"])
def schedule_payment_processes():
    if not logged_in():
        return error_response("Please log in first.", 401)

    data = request.get_json(silent=True) or {}

    try:
        algorithm = str(data.get("algorithm", "FCFS")).upper()
        quantum = int(data.get("quantum", 2))

        connection = get_db_connection()
        if connection is None:
            return error_response("Database connection failed.", 500)

        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute(
                """
                SELECT pl.process_id, pl.transaction_id,
                       pl.arrival_time, pl.burst_time,
                       pl.priority_level
                FROM process_logs pl
                JOIN transactions t
                  ON t.transaction_id = pl.transaction_id
                WHERE pl.process_state = 'READY'
                  AND t.user_id = %s
                  AND t.status = 'PENDING'
                ORDER BY pl.created_at, pl.process_id
                """,
                (session["user_id"],)
            )

            rows = cursor.fetchall()

            if not rows:
                return jsonify({
                    "message": "No pending payment processes found.",
                    "count": 0,
                    "results": []
                })

            processes = [
                {
                    "process_id": str(row["process_id"]),
                    "arrival_time": int(row["arrival_time"] or 0),
                    "burst_time": int(row["burst_time"] or 1),
                    "priority": int(row["priority_level"] or 3)
                }
                for row in rows
            ]

            results = schedule_processes(
                processes,
                algorithm=algorithm,
                quantum=quantum
            )

            # Map scheduler results back to their database rows.
            row_by_id = {str(row["process_id"]): row for row in rows}

            for result in results:
                original = row_by_id[str(result["process_id"])]

                cursor.execute(
                    """
                    UPDATE process_logs
                    SET process_state = 'COMPLETED',
                        scheduling_algorithm = %s,
                        arrival_time = %s,
                        burst_time = %s,
                        waiting_time = %s,
                        turnaround_time = %s
                    WHERE process_id = %s
                      AND process_state = 'READY'
                    """,
                    (
                        algorithm,
                        result["arrival_time"],
                        result["burst_time"],
                        result["waiting_time"],
                        result["turnaround_time"],
                        original["process_id"]
                    )
                )

                if cursor.rowcount != 1:
                    raise RuntimeError(
                        "A payment process was not updated."
                    )

                cursor.execute(
                    """
                    UPDATE transactions
                    SET status = 'COMPLETED'
                    WHERE transaction_id = %s
                      AND user_id = %s
                      AND status = 'PENDING'
                    """,
                    (
                        original["transaction_id"],
                        session["user_id"]
                    )
                )

                if cursor.rowcount != 1:
                    raise RuntimeError(
                        "A payment transaction was not updated."
                    )

            connection.commit()

            return jsonify({
                "algorithm": algorithm,
                "count": len(results),
                "results": results,
                "message": "Payment processes scheduled and transaction statuses saved."
            })

        except Exception:
            connection.rollback()
            raise

        finally:
            cursor.close()
            connection.close()

    except (KeyError, TypeError, ValueError) as exc:
        return error_response(str(exc))

    except Exception:
        app.logger.exception("Payment scheduling failed")
        return error_response("Payment scheduling failed.", 500)



@app.route("/api/receipt/<int:transaction_id>", methods=["GET"])
def download_receipt(transaction_id):
    if "user_id" not in session:
        return jsonify({"error": "Please log in first"}), 401

    connection = get_db_connection()
    if connection is None:
        return jsonify({"error": "Database connection failed"}), 500

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT transaction_id, source_currency,
                   destination_currency, source_amount,
                   exchange_rate, fee_amount,
                   converted_amount, status, created_at
            FROM transactions
            WHERE transaction_id = %s AND user_id = %s
        """, (transaction_id, session["user_id"]))

        transaction = cursor.fetchone()

        if not transaction:
            return jsonify({"error": "Transaction not found"}), 404

        pdf_buffer = BytesIO()
        document = SimpleDocTemplate(
            pdf_buffer,
            pagesize=A4,
            rightMargin=50,
            leftMargin=50,
            topMargin=50,
            bottomMargin=50
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReceiptTitle",
            parent=styles["Title"],
            textColor=colors.HexColor("#173B70"),
            alignment=TA_CENTER,
            fontSize=22,
            spaceAfter=10
        )

        story = [
            Paragraph("SmartCross", title_style),
            Paragraph("International Payment Receipt", styles["Heading2"]),
            Spacer(1, 18),
            Paragraph(
                "Academic simulation only — no real money was transferred.",
                styles["Normal"]
            ),
            Spacer(1, 18)
        ]

        created_at = transaction["created_at"]
        if created_at:
            created_at = str(created_at)
        else:
            created_at = "Not available"

        rows = [
            ["Receipt Detail", "Value"],
            ["Transaction ID", str(transaction["transaction_id"])],
            ["Date", created_at],
            ["Payment Status", str(transaction["status"])],
            ["Amount Sent",
             f'{transaction["source_currency"]} '
             f'{float(transaction["source_amount"]):,.2f}'],
            ["Exchange Rate",
             f'{float(transaction["exchange_rate"]):,.6f}'],
            ["Transaction Fee",
             f'{transaction["source_currency"]} '
             f'{float(transaction["fee_amount"]):,.2f}'],
            ["Amount After Conversion",
             f'{transaction["destination_currency"]} '
             f'{float(transaction["converted_amount"]):,.2f}']
        ]

        table = Table(rows, colWidths=[190, 280])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#173B70")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ("BACKGROUND", (0, 1), (-1, -1), colors.whitesmoke),
            ("PADDING", (0, 0), (-1, -1), 10),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
        ]))

        story.append(table)
        story.append(Spacer(1, 25))
        story.append(Paragraph(
            "This receipt confirms a simulated transaction recorded "
            "by the SmartCross academic project.",
            styles["Italic"]
        ))

        document.build(story)
        pdf_buffer.seek(0)

        return send_file(
            pdf_buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"SmartCross_Receipt_{transaction_id}.pdf"
        )

    except Exception:
        app.logger.exception("PDF receipt generation failed")
        return jsonify({"error": "Could not generate PDF receipt"}), 500

    finally:
        cursor.close()
        connection.close()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
