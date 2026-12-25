
from currency import convert_currency

try:
    quote = convert_currency(10000, "USD")
    print("Currency conversion successful!")
    print(quote)
except Exception as error:
    print("Error:", error)
