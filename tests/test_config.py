# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The console's settings, layered as drishti-console's: application.yaml < application.local.yaml < the settings files' console.* keys
< environment < command line; secrets never shown."""
import pytest

from app.core.config import load_settings


@pytest.fixture
def cfg(tmp_path):
    d = tmp_path / "config"
    d.mkdir()
    (d / "application.yaml").write_text("server:\n  port: ${SUCI_CONSOLE_PORT:19480}\nbackend:\n  urls: ${SUCI_SERVERS:}\n"
                                        "auth:\n  token_secret: ${SUCI_TOKEN_SECRET:}\n  secure_cookie: true\n", encoding="utf-8")
    return d


def test_the_defaults_and_their_placeholders(cfg):
    s = load_settings(cfg, [], environ={})
    assert s.get("server.port") == 19480
    assert s.servers == ["http://127.0.0.1:19490"], "development default when nothing names a server"
    assert load_settings(cfg, [], environ={"SUCI_CONSOLE_PORT": "19581"}).get("server.port") == 19581


def test_each_layer_beats_the_one_before(cfg, tmp_path):
    (cfg / "application.local.yaml").write_text("server:\n  port: 19500\n", encoding="utf-8")
    assert load_settings(cfg, [], environ={}).get("server.port") == 19500
    ini = tmp_path / "base.ini"
    ini.write_text("[suci.database]\nurl=jdbc:postgresql://db/suci\n[console.server]\nport=19600\n[console.backend]\nurls=http://a:19490,http://b:19490\n", encoding="utf-8")
    s = load_settings(cfg, [f"--settings={ini}"], environ={})
    assert s.get("server.port") == 19600 and s.servers == ["http://a:19490", "http://b:19490"]
    assert s.get("suci") is None and s.get("database") is None, "the server's keys are not the console's"
    s = load_settings(cfg, [f"--settings={ini}"], environ={"SUCI_CONSOLE__SERVER__PORT": "19700"})
    assert s.get("server.port") == 19700
    s = load_settings(cfg, [f"--settings={ini}", "--server.port=19800"], environ={"SUCI_CONSOLE__SERVER__PORT": "19700"})
    assert s.get("server.port") == 19800


def test_a_later_settings_file_wins_and_secrets_are_masked(cfg, tmp_path):
    base, secrets = tmp_path / "base.ini", tmp_path / "secrets.ini"
    base.write_text("[console.auth]\ntoken_secret=placeholder\n", encoding="utf-8")
    secrets.write_text("[console.auth]\ntoken_secret=the-real-secret-0123456789abcdef-xyz\n", encoding="utf-8")
    s = load_settings(cfg, ["--settings", f"{base},{secrets}"], environ={})
    assert s.get("auth.token_secret") == "the-real-secret-0123456789abcdef-xyz"
    assert s.shown()["auth.token_secret"] == "••••"


def test_a_relative_settings_file_is_refused(cfg):
    with pytest.raises(SystemExit):
        load_settings(cfg, ["--settings=base.ini"], environ={})


def test_sign_in_on_needs_real_secrets(cfg):
    with pytest.raises(RuntimeError, match="session_secret"):
        load_settings(cfg, [], environ={}).check()


def test_an_admin_row_beats_the_files_but_never_a_launch_setting(cfg, tmp_path):
    (cfg / "application.local.yaml").write_text("auth:\n  recheck_seconds: 30\n", encoding="utf-8")
    s = load_settings(cfg, ["--server.port=19900"], environ={}).with_rows(
        {"console.auth.recheck_seconds": "5", "console.server.port": "19111", "console.auth.token_secret": "never-from-a-row"})
    assert s.get("auth.recheck_seconds") == 5 and s.origin("auth.recheck_seconds") == "Admin override row"
    assert s.get("server.port") == 19900 and s.origin("server.port") == "argument", "the launch setting wins"
    assert s.get("auth.token_secret") is None, "a row never carries a secret"


def test_every_value_knows_where_it_came_from(cfg, tmp_path):
    ini = tmp_path / "base.ini"
    ini.write_text("[console.backend]\nurls=http://a:19490\n", encoding="utf-8")
    s = load_settings(cfg, [f"--settings={ini}"], environ={"SUCI_CONSOLE__AUTH__SECURE_COOKIE": "false"})
    assert s.origin("server.port") == "application.yaml"
    assert s.origin("backend.urls") == f"settings file {ini}"
    assert s.origin("auth.secure_cookie") == "environment SUCI_CONSOLE__AUTH__SECURE_COOKIE"


def test_a_secret_can_come_from_a_mounted_file(cfg, tmp_path):
    f = tmp_path / "token"
    f.write_text("from-the-mounted-secret-0123456789abcdef\nignored\n", encoding="utf-8")
    s = load_settings(cfg, [f"--auth.token_secret_file={f}"], environ={})
    assert s.get("auth.token_secret") == "from-the-mounted-secret-0123456789abcdef"
    assert s.get("auth.token_secret_file") is None


def test_production_refuses_what_development_allows(cfg, tmp_path):
    ini = tmp_path / "prod.ini"
    ini.write_text("[roots]\nsuci.profile=production\n[console.auth]\nsecure_cookie=false\ntoken_secret=" + "t" * 40 + "\nsession_secret=" + "s" * 40 + "\n", encoding="utf-8")
    s = load_settings(cfg, [f"--settings={ini}"], environ={})
    assert s.get("profile") == "production", "the server's profile name, shared"
    with pytest.raises(RuntimeError, match="production profile refuses.*secure_cookie.*no Sūci server"):
        s.check()
    ok = tmp_path / "ok.ini"
    ok.write_text(ini.read_text(encoding="utf-8").replace("secure_cookie=false", "secure_cookie=true") + "[console.backend]\nurls=https://suci-1:19490\n")
    load_settings(cfg, [f"--settings={ok}"], environ={}).check()


def test_the_console_reads_its_admin_rows_from_the_server_at_start(server):
    from app.core.app import create_app
    from app.core.config import Settings
    from tests.fake_server import SECRET
    server.console_rows = {"console.auth.recheck_seconds": "3"}
    app = create_app(Settings({"backend": {"urls": "http://suci-1:19490"},
                               "auth": {"token_secret": SECRET, "session_secret": "s" * 40, "secure_cookie": False}}), transport=server.transport())
    assert app.state.settings.get("auth.recheck_seconds") == 3 and app.state.auth.recheck == 3.0
    assert "GET /api/v1/console/settings" in server.calls
