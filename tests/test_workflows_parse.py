"""Every workflow file must be valid YAML. A colon followed by a space inside an unquoted step name made
release-please.yml invalid from #93 until the fix: GitHub then ran no release-please job and refused to start it
(5 Dec 2026), so no release pull request opened."""
import pathlib

import pytest

yaml = pytest.importorskip("yaml")

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


@pytest.mark.skipif(not FILES, reason="not run from a source checkout")
@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_workflow_is_valid_yaml(path):
    doc = yaml.safe_load(path.read_text())
    assert isinstance(doc, dict) and "jobs" in doc
