import json

import pytest

from controltrace.llm import smoke

VALID = {"document_id": "doc-zephyr-0001", "category": "meeting_notes",
         "confidence": 0.9, "rationale": "Has agenda and action items."}


def test_valid_output_passes():
    parsed, err = smoke.validate(json.dumps(VALID))
    assert err is None and parsed.category == "meeting_notes"


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(category="spaceship"),          # not an allowed label
    lambda d: d.update(confidence=1.5),                # out of range
    lambda d: d.update(confidence="0.9"),              # strict: no str->float coercion
    lambda d: d.update(extra_field="x"),               # extra keys forbidden
    lambda d: d.pop("rationale"),                      # missing field
])
def test_invalid_outputs_fail(mutate):
    d = dict(VALID)
    mutate(d)
    parsed, err = smoke.validate(json.dumps(d))
    assert parsed is None and err


def test_non_json_and_none_fail():
    assert smoke.validate("not json")[0] is None
    assert smoke.validate(None) == (None, "no content returned")


def test_schema_is_closed():
    assert smoke.json_schema().get("additionalProperties") is False
