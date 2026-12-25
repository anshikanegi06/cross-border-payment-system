
import requests
from datetime import datetime, timezone

API_URL = "https://api.frankfurter.dev/v2"


def convert_currency(amount, destination_currency):
    if amount <= 0:
        raise ValueError("Amount must be greater than zero.")

    destination_currency = destination_currency.strip().upper()

    if destination_currency == "INR":
        raise ValueError("Choose a destination currency other than INR.")

    try:
        response = requests.get(
            f"{API_URL}/rate/INR/{destination_currency}",
            timeout=10
        )
        response.raise_for_status()
        data = response.json()

        rate = float(data["rate"])
        rate_date = data["date"]

    except requests.RequestException as error:
        raise RuntimeError(
            "Live exchange rate API is unavailable. Please try again."
        ) from error
    except (KeyError, TypeError, ValueError) as error:
        raise RuntimeError(
            "Could not read the exchange rate from the API."
        ) from error

    fee = round(amount * 0.01, 2)
    converted_amount = round((amount - fee) * rate, 2)

    return {
        "source_currency": "INR",
        "destination_currency": destination_currency,
        "source_amount": round(amount, 2),
        "exchange_rate": rate,
        "fee": fee,
        "converted_amount": converted_amount,
        "rate_date": rate_date,
        "rate_updated_at": rate_date
    }
