
from payment import create_payment

try:
    result = create_payment(
        user_id=1,
        amount=10000,
        destination_currency="USD"
    )

    print("Payment request created!")
    print(result)

except Exception as error:
    print("Payment failed:", error)
