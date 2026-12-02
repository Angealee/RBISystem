"""The built-in walk through every screen (used to check the packaged program)."""

from app.smoketest import run_smoke_test


def _configure(monkeypatch, tmp_path, dba_settings, demo_world, password):
    folder = tmp_path / "settings"
    folder.mkdir(exist_ok=True)
    (folder / "config.ini").write_text(
        f"[database]\nhost = {dba_settings.host}\nport = {dba_settings.port}\n"
        f"name = {demo_world.database_name}\n", encoding="utf-8")
    monkeypatch.setenv("RBI_CONFIG_DIR", str(folder))
    monkeypatch.setenv("RBI_SMOKE_USER", demo_world.admin.username)
    monkeypatch.setenv("RBI_SMOKE_PASSWORD", password)


def test_every_screen_is_visited_and_pictured(gui, monkeypatch, tmp_path, dba_settings, demo_world):
    _configure(monkeypatch, tmp_path, dba_settings, demo_world, demo_world.admin.password)
    output = tmp_path / "pictures"
    assert run_smoke_test(output) == 0
    report = (output / "report.txt").read_text(encoding="utf-8")
    assert "All steps worked." in report and "FAIL" not in report
    for name in ("light_dashboard", "dark_audit", "narrow_backup", "dialog_inhabitants_add"):
        assert (output / f"{name}.png").stat().st_size > 2000, name
    assert report.count("PASS") >= 24


def test_a_wrong_password_is_reported_not_hidden(gui, monkeypatch, tmp_path, dba_settings,
                                                 demo_world):
    _configure(monkeypatch, tmp_path, dba_settings, demo_world, "Not-The-Password-1!")
    assert run_smoke_test(tmp_path / "pictures") == 1
    assert "did not reach the main window" in (tmp_path / "pictures" / "report.txt").read_text()


def test_without_credentials_nothing_runs(gui, monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("RBI_SMOKE_USER", raising=False)
    monkeypatch.delenv("RBI_SMOKE_PASSWORD", raising=False)
    assert run_smoke_test(tmp_path / "pictures") == 2
    assert "RBI_SMOKE_USER" in capsys.readouterr().out
