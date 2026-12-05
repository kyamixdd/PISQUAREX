"""Shared terminal output helpers."""
import json


def print_json(value) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False, default=str))


def print_table(rows) -> None:
    if not rows:
        print("(no entries)")
        return
    width = max(len(str(key)) for key, _ in rows)
    for key, value in rows:
        print(f"{key:<{width}}  {value}")
