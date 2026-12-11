import json
import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

from scripts import init_env
from src.common import config


def test_settings_load_root_dotenv_from_another_working_directory(tmp_path, monkeypatch):
    module_path = tmp_path / "src" / "common" / "config.py"
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (tmp_path / ".env").write_text(
        "JWT_SECRET_KEY=synthetic-root-secret-at-least-32-bytes\nACCESS_TOKEN_EXPIRE_MINUTES=15\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "__file__", str(module_path))
    for key in ("JWT_SECRET_KEY", "JWT_ALGORITHM", "ACCESS_TOKEN_EXPIRE_MINUTES"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.chdir(elsewhere)

    settings = config.load_settings()

    assert settings.jwt_secret_key == "synthetic-root-secret-at-least-32-bytes"
    assert settings.access_token_expire_seconds == 900


def test_process_environment_overrides_dotenv(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("DATABASE_URL=postgresql://from-file/db\n", encoding="utf-8")
    monkeypatch.setattr(config, "__file__", str(tmp_path / "src" / "common" / "config.py"))
    monkeypatch.setenv("DATABASE_URL", "postgresql://from-process/db")

    config.load_environment()

    assert os.environ["DATABASE_URL"] == "postgresql://from-process/db"


def test_database_loads_dotenv_before_creating_engine(tmp_path):
    (tmp_path / ".env").write_text(
        "DATABASE_URL=postgresql+psycopg://matchmate@127.0.0.1:55439/from_dotenv\n",
        encoding="utf-8",
    )
    module_path = str(tmp_path / "src" / "common" / "config.py")
    command = (
        "import json; import src.common.config as config; "
        f"config.__file__ = {module_path!r}; "
        "from src.common.database import engine; "
        "print(json.dumps([engine.dialect.name, engine.url.port, engine.url.database])); "
        "engine.dispose()"
    )
    environment = os.environ.copy()
    environment.pop("DATABASE_URL", None)
    result = subprocess.run(
        [sys.executable, "-B", "-c", command],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )

    assert json.loads(result.stdout) == ["postgresql", 55439, "from_dotenv"]


def test_database_defaults_to_postgresql_without_dotenv(tmp_path):
    module_path = str(tmp_path / "src" / "common" / "config.py")
    command = (
        "import src.common.config as config; "
        f"config.__file__ = {module_path!r}; "
        "from src.common.database import engine; "
        "print(engine.dialect.name); engine.dispose()"
    )
    environment = os.environ.copy()
    environment.pop("DATABASE_URL", None)
    result = subprocess.run(
        [sys.executable, "-B", "-c", command],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == "postgresql"


def test_init_env_extends_existing_file_and_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(init_env, "__file__", str(tmp_path / "scripts" / "init_env.py"))
    path = tmp_path / ".env"
    path.write_text(
        "# Existing settings\n"
        "JWT_SECRET_KEY=existing-signing-key-at-least-32-bytes\n"
        "MEMBER2_POSTGRES_PASSWORD=existing-password\n"
        "MEMBER2_POSTGRES_DB=existing_database\n",
        encoding="utf-8",
    )

    init_env.main()
    first = path.read_text(encoding="utf-8")
    values = dotenv_values(path, interpolate=False)
    init_env.main()

    assert path.read_text(encoding="utf-8") == first
    assert first.startswith("# Existing settings\n")
    assert values["JWT_SECRET_KEY"] == "existing-signing-key-at-least-32-bytes"
    assert values["POSTGRES_PASSWORD"] == "existing-password"
    assert values["POSTGRES_DB"] == "existing_database"
    assert "MEMBER2_POSTGRES_PASSWORD" not in values
    assert values["DATABASE_URL"].startswith("postgresql+psycopg://")
    assert "MATCHMATE_DOCKER_DATABASE_URL" not in values


def test_init_env_fills_blank_secrets_in_example(tmp_path, monkeypatch):
    monkeypatch.setattr(init_env, "__file__", str(tmp_path / "scripts" / "init_env.py"))
    path = tmp_path / ".env"
    example = Path(__file__).resolve().parents[2] / ".env.example"
    path.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")

    init_env.main()
    values = dotenv_values(path, interpolate=False)

    assert len(values["JWT_SECRET_KEY"]) >= 32
    assert len(values["POSTGRES_PASSWORD"]) >= 32
    assert path.read_text(encoding="utf-8").count("JWT_SECRET_KEY=") == 1
    assert path.read_text(encoding="utf-8").count("POSTGRES_PASSWORD=") == 1


def test_init_env_migrates_legacy_compose_url_and_resolves_variables(tmp_path, monkeypatch):
    monkeypatch.setattr(init_env, "__file__", str(tmp_path / "scripts" / "init_env.py"))
    path = tmp_path / ".env"
    path.write_text(
        "MEMBER2_POSTGRES_DB=existing_database\n"
        "MEMBER2_POSTGRES_PASSWORD=existing-password\n"
        "MEMBER2_POSTGRES_PORT=55432\n"
        "COMPOSE_FILE=compose.yaml:compose.postgres.yaml\n"
        "DATABASE_URL=postgresql://matchmate@localhost:55432/old\n"
        "MATCHMATE_DOCKER_DATABASE_URL=postgresql+psycopg://matchmate:"
        "${MEMBER2_POSTGRES_PASSWORD}@postgres:5432/${MEMBER2_POSTGRES_DB}\n",
        encoding="utf-8",
    )

    init_env.main()
    values = dotenv_values(path)

    assert values["DATABASE_URL"] == (
        "postgresql+psycopg://matchmate:existing-password@postgres:5432/existing_database"
    )
    assert values["POSTGRES_USER"] == "matchmate"
    assert "COMPOSE_FILE" not in values
    assert "MEMBER2_POSTGRES" not in path.read_text(encoding="utf-8")
