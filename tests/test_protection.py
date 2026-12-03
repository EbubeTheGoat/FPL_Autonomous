import subprocess

from quality_control.protection import check_protected_changes


def _initialise_repository(root):
    subprocess.run(
        ["git", "init"],
        cwd=root,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=root,
        check=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=root,
        check=True,
    )


def _commit_all(root):
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(
        ["git", "commit", "-m", "initial"],
        cwd=root,
        check=True,
        capture_output=True,
    )


def test_protected_change_is_detected(tmp_path):
    _initialise_repository(tmp_path)
    protected = tmp_path / "QUALITY_CONTROL.md"
    protected.write_text("original", encoding="utf-8")
    _commit_all(tmp_path)
    protected.write_text("changed", encoding="utf-8")

    result = check_protected_changes(tmp_path)

    assert result.passed is False
    assert "QUALITY_CONTROL.md" in result.stderr


def test_unprotected_change_is_allowed(tmp_path):
    _initialise_repository(tmp_path)
    ordinary = tmp_path / "notes.txt"
    ordinary.write_text("original", encoding="utf-8")
    _commit_all(tmp_path)
    ordinary.write_text("changed", encoding="utf-8")

    result = check_protected_changes(tmp_path)

    assert result.passed is True


def test_untracked_protected_file_is_detected(tmp_path):
    _initialise_repository(tmp_path)
    ordinary = tmp_path / "notes.txt"
    ordinary.write_text("initial", encoding="utf-8")
    _commit_all(tmp_path)
    protected = tmp_path / "quality_control" / "validation.py"
    protected.parent.mkdir()
    protected.write_text("tampered", encoding="utf-8")

    result = check_protected_changes(tmp_path)

    assert result.passed is False
    assert "quality_control/validation.py" in result.stderr


def test_human_approved_protected_change_is_allowed(tmp_path):
    _initialise_repository(tmp_path)
    protected = tmp_path / "QUALITY_CONTROL.md"
    protected.write_text("original", encoding="utf-8")
    _commit_all(tmp_path)
    protected.write_text("changed", encoding="utf-8")

    result = check_protected_changes(
        tmp_path,
        approved_paths={"QUALITY_CONTROL.md"},
    )

    assert result.passed is True


def test_hidden_protected_directory_is_detected(tmp_path):
    _initialise_repository(tmp_path)
    ordinary = tmp_path / "notes.txt"
    ordinary.write_text("initial", encoding="utf-8")
    _commit_all(tmp_path)
    workflow = tmp_path / ".github" / "workflows" / "quality.yml"
    workflow.parent.mkdir(parents=True)
    workflow.write_text("changed", encoding="utf-8")

    result = check_protected_changes(tmp_path)

    assert result.passed is False
    assert ".github/workflows/quality.yml" in result.stderr


def test_modifying_existing_test_requires_approval(tmp_path):
    _initialise_repository(tmp_path)
    test_file = tmp_path / "tests" / "test_example.py"
    test_file.parent.mkdir()
    test_file.write_text("def test_original(): pass", encoding="utf-8")
    _commit_all(tmp_path)
    test_file.write_text("def test_weakened(): pass", encoding="utf-8")

    result = check_protected_changes(tmp_path)

    assert result.passed is False
    assert "tests/test_example.py" in result.stderr


def test_adding_new_test_file_is_allowed(tmp_path):
    _initialise_repository(tmp_path)
    ordinary = tmp_path / "notes.txt"
    ordinary.write_text("initial", encoding="utf-8")
    _commit_all(tmp_path)
    new_test = tmp_path / "tests" / "test_new_feature.py"
    new_test.parent.mkdir()
    new_test.write_text("def test_new_feature(): pass", encoding="utf-8")

    result = check_protected_changes(tmp_path)

    assert result.passed is True
