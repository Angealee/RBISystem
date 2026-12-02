"""The installation self-check and the program-folder helpers."""

import sys
from pathlib import Path

from app.core import paths
from app.selfcheck import CHECKS, run_self_check


def test_self_check_passes_and_writes_its_report(gui, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("RBI_CONFIG_DIR", str(tmp_path))
    assert run_self_check() == 0
    report = (tmp_path / "selfcheck.txt").read_text(encoding="utf-8")
    assert "All checks passed." in report and report.count("PASS") == len(CHECKS)
    assert "FAIL" not in report and "self-check" in capsys.readouterr().out


def test_self_check_reports_every_failure(gui, tmp_path, monkeypatch):
    monkeypatch.setenv("RBI_CONFIG_DIR", str(tmp_path))

    def broken():
        raise RuntimeError("the font is gone")

    monkeypatch.setattr("app.selfcheck.CHECKS", (("PDF font", broken), *CHECKS[2:3]))
    assert run_self_check() == 1
    report = (tmp_path / "selfcheck.txt").read_text(encoding="utf-8")
    assert "FAIL  PDF font: RuntimeError: the font is gone" in report
    assert "PASS  Charts" in report and "1 check(s) failed." in report


def test_folders_from_source_and_from_a_packaged_program(monkeypatch, tmp_path):
    assert not paths.is_frozen()
    assert paths.bundle_directory() == paths.install_directory() == paths.PROJECT_ROOT
    assert (paths.PROJECT_ROOT / "database" / "01_schema.sql").is_file()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "unpacked"), raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "app" / "RBISystem.exe"))
    assert paths.is_frozen()
    assert paths.bundle_directory() == Path(tmp_path / "unpacked")
    assert paths.install_directory() == Path(tmp_path / "app").resolve()


def test_user_files_live_in_the_release_folder_above_the_program_folders(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    for program in ("RBISystem", "RBISetup"):
        monkeypatch.setattr(sys, "executable", str(tmp_path / "release" / program / f"{program}.exe"))
        assert paths.install_directory() == (tmp_path / "release").resolve()
