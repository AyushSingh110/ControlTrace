import pytest

from controltrace.utils.hardware import parse_cuda_version

LEGACY = "| NVIDIA-SMI 580.95       Driver Version: 580.95       CUDA Version: 13.1     |"
UMD = "| NVIDIA-SMI 621.40   Driver Version: 621.40   CUDA UMD Version: 13.5   |"


@pytest.mark.parametrize(("header", "expected"), [
    (LEGACY, "13.1"),
    (UMD, "13.5"),
    ("| NVIDIA-SMI 621.40   Driver Version: 621.40 |", None),
    ("", None),
])
def test_parse_cuda_version_formats(header, expected):
    assert parse_cuda_version(header) == expected


def test_parse_cuda_version_takes_first_when_both_present():
    assert parse_cuda_version(f"{UMD}\n{LEGACY}") == "13.5"
    assert parse_cuda_version(f"{LEGACY}\n{UMD}") == "13.1"


def test_parse_cuda_version_handles_none():
    assert parse_cuda_version(None) is None  # type: ignore[arg-type]
