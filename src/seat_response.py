import json


def seat_response(result):
    raw = result["Payload"].read()
    unavailable = 502, {"error": "Seat count unavailable"}
    if "FunctionError" in result:
        return unavailable

    try:
        data = json.loads(raw)
    except ValueError:
        return unavailable

    seats = data.get("seats") if isinstance(data, dict) else None
    if type(seats) is not int or seats < 0:
        return unavailable
    return 200, {"seats": seats}
