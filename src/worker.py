"""Controlled demo results. There is no registration database."""
import json


def handler(event, context):
    scenario = event["scenario"]
    lookup_id = event["lookup_id"]
    if scenario == "error":
        print(json.dumps({"lookup_id": lookup_id, "step": "worker",
                          "outcome": "lookup_failed"}))
        raise RuntimeError("Simulated seat lookup failure")
    result = {"open": {"seats": 12}, "full": {"seats": 0}, "missing": {}}[scenario]
    print(json.dumps({"lookup_id": lookup_id, "step": "worker",
                      "outcome": "count_returned" if "seats" in result else "missing_count"}))
    return result
