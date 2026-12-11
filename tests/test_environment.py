import importlib.util
import os
import site
import sys


def test_running_inside_controltrace_env():
    assert os.path.basename(sys.prefix.rstrip("\\/")) == "controltrace", sys.prefix


def test_python_version_is_311():
    assert sys.version_info[:2] == (3, 11)


def test_user_site_packages_disabled():
    assert os.environ.get("PYTHONNOUSERSITE") == "1"
    assert site.ENABLE_USER_SITE is False


def test_no_heavyweight_or_hosted_llm_packages_installed():
    forbidden = ["torch", "tensorflow", "transformers", "openai", "anthropic"]
    present = [m for m in forbidden if importlib.util.find_spec(m) is not None]
    assert present == [], f"unexpected packages in env: {present}"
