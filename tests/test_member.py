import pytest

from controltrace.utils.member import (
    MemberIdError,
    implementation_history_path,
    member_reports_dir,
    report_path,
    resolve_member_id,
)
from controltrace.utils.paths import project_root


def test_explicit_member_id_wins(monkeypatch):
    monkeypatch.setenv("CONTROLTRACE_MEMBER_ID", "1")
    assert resolve_member_id(2) == 2


def test_env_member_id(monkeypatch):
    monkeypatch.setenv("CONTROLTRACE_MEMBER_ID", "3")
    assert resolve_member_id() == 3


@pytest.mark.parametrize("bad", ["0", "4", "x", ""])
def test_invalid_member_id_rejected(monkeypatch, bad):
    monkeypatch.setenv("CONTROLTRACE_MEMBER_ID", bad)
    with pytest.raises(MemberIdError):
        resolve_member_id()


def test_missing_member_id_has_no_silent_default(monkeypatch):
    monkeypatch.delenv("CONTROLTRACE_MEMBER_ID", raising=False)
    with pytest.raises(MemberIdError):
        resolve_member_id()


def test_member_2_paths():
    root = project_root()
    assert implementation_history_path(2) == root / "IMPLEMENTATION_2.md"
    assert member_reports_dir(2) == root / "reports" / "member_2"


def test_report_path_naming_and_no_overwrite(tmp_path, monkeypatch):
    import controltrace.utils.member as member_mod

    monkeypatch.setattr(member_mod, "reports_dir", lambda: tmp_path)
    (tmp_path / "member_2").mkdir()
    first = report_path(2, 1, "Initialization")
    assert first.name == "PROMPT_001_INITIALIZATION.md"
    first.write_text("original")
    retry = report_path(2, 1, "Initialization")
    assert retry.name == "PROMPT_001_INITIALIZATION_RETRY_1.md"
    assert first.read_text() == "original"
