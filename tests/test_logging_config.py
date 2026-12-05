import json
import logging
import sys

from pi2x.logging_config import JsonLinesFormatter


def test_json_formatter_emits_fields_and_redacts_secrets():
    record = logging.LogRecord(
        "pi2x.workspace", logging.ERROR, __file__, 20,
        "Failed with api_key=%s", ("private-value",), None,
    )
    record.event = "provider_failure"
    record.session_id = "session-1"
    try:
        raise RuntimeError('response contained "token": "another-private-value"')
    except RuntimeError:
        record.exc_info = sys.exc_info()

    formatted = JsonLinesFormatter().format(record)
    payload = json.loads(formatted)

    assert payload["level"] == "ERROR"
    assert payload["logger"] == "pi2x.workspace"
    assert payload["event"] == "provider_failure"
    assert payload["session_id"] == "session-1"
    assert "private-value" not in formatted
    assert "another-private-value" not in formatted
    assert "[REDACTED]" in payload["message"]
    assert payload["exception"]
