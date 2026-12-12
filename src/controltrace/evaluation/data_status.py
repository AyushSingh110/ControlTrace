# Reporting status of an evaluation input, derived from the traces' own source field first.
from __future__ import annotations

import re
from collections.abc import Iterable

from controltrace.schema import FIXTURE_SOURCE

FIXTURE_TAG = "FIXTURE_SMOKE_TEST_ONLY"
FIXTURE_STATUS = "FIXTURE_SMOKE_TEST_ONLY — NOT EXPERIMENTAL RESULTS"
EXPERIMENTAL_STATUS = "EXPERIMENTAL_DATA"
PILOT_STATUS = "PILOT_DATA"
VERIFICATION_STATUS = "VERIFICATION_ONLY_NOT_EXPERIMENTAL"
LEGACY_VERIFICATION_STATUS = "VERIFICATION_ONLY_NOT_TRACK2"
UNLABELLED_STATUS = "UNLABELLED — NOT FOR REPORTING"
DATA_STATUS_CHOICES = (EXPERIMENTAL_STATUS, PILOT_STATUS, VERIFICATION_STATUS,
                       LEGACY_VERIFICATION_STATUS, FIXTURE_TAG)
PILOT_BANNER = "PILOT_DATA — NOT EXPERIMENTAL CLAIMS"
# Experimental status needs a positive runner tag (`--source-tag experimental_*`) on every trace.
EXPERIMENTAL_SOURCE_TAG = re.compile(r":experimental[a-z0-9_]*$")


def detected_tag(sources: Iterable[str]) -> str | None:
    # Most restrictive tag present in any trace wins: fixture > verification > pilot.
    lowered = {s.lower() for s in sources}
    if FIXTURE_SOURCE.lower() in lowered or any("fixture" in s for s in lowered):
        return FIXTURE_TAG
    if any("verification" in s for s in lowered):
        return VERIFICATION_STATUS
    if any("pilot" in s for s in lowered):
        return PILOT_STATUS
    return None


def status_banner(data_status: str) -> str:
    # Figure subtitle; empty only for experimental data.
    if data_status == EXPERIMENTAL_STATUS:
        return ""
    if data_status == PILOT_STATUS:
        return f"\n{PILOT_BANNER}"
    note = "" if "NOT EXPERIMENTAL" in data_status else " — not experimental results"
    return f"\n{data_status}{note}"


def experimental_tagged(sources: Iterable[str]) -> bool:
    tags = [bool(EXPERIMENTAL_SOURCE_TAG.search(s)) for s in sources]
    return bool(tags) and all(tags)


def _compatible(detected: str, requested: str | None) -> bool:
    if requested is None or requested == detected:
        return True
    return detected == VERIFICATION_STATUS and requested == LEGACY_VERIFICATION_STATUS


def resolve_status(sources: Iterable[str], requested: str | None = None) -> tuple[str, str]:
    # Returns (display status, short tag); a source-detected tag can never be relabelled.
    sources = list(sources)
    if requested is not None and requested not in DATA_STATUS_CHOICES:
        raise ValueError(f"data_status must be one of {DATA_STATUS_CHOICES}")
    detected = detected_tag(sources)
    if detected is not None:
        if not _compatible(detected, requested):
            raise ValueError(f"trace sources mark this data {detected}; it cannot be labelled "
                             f"{requested}")
        return (FIXTURE_STATUS, FIXTURE_TAG) if detected == FIXTURE_TAG else (detected, detected)
    if requested == FIXTURE_TAG:
        return FIXTURE_STATUS, FIXTURE_TAG
    if requested == EXPERIMENTAL_STATUS and not experimental_tagged(sources):
        raise ValueError("EXPERIMENTAL_DATA requires every trace source to end in an "
                         "':experimental*' runner tag")
    if requested is None:
        return UNLABELLED_STATUS, "UNLABELLED"
    return requested, requested
