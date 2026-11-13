import pandas as pd
import pytest
from fastapi.testclient import TestClient

APP_ENV = [
    "CARTO_BASEMAP_KEY", "DATABRICKS_AGENT_ENDPOINT", "DATABRICKS_HOST", "DATABRICKS_SERVER_HOSTNAME",
    "DATABRICKS_WAREHOUSE_ID", "DATABRICKS_HTTP_PATH", "DATABRICKS_CLIENT_ID", "DATABRICKS_CLIENT_SECRET",
    "DATABRICKS_TOKEN",
]


class FakeService:
    def load_partner_data(self):
        return {"isochrones": [], "stores": []}

    def load_ma_boundary(self):
        return None

    def __getattr__(self, name):  # load_stores, load_competitors, ...
        return lambda: []


class FakeDB:
    def execute_query(self, sql):
        return pd.DataFrame({"test": [1]})


@pytest.fixture
def settings_for(monkeypatch):
    from core import config

    def _make(**env):
        for k in APP_ENV:
            monkeypatch.delenv(k, raising=False)
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        config.get_settings.cache_clear()
        return config.get_settings()

    yield _make
    config.get_settings.cache_clear()


@pytest.fixture
def client(monkeypatch, settings_for):
    def _make(**env):
        settings_for(**env)
        import main
        from api.routes import health, init
        monkeypatch.setattr(init, "get_data_service", lambda: FakeService())
        monkeypatch.setattr(health, "get_db", lambda: FakeDB())
        return TestClient(main.app)
    return _make


def test_basemap_not_configured_without_key(settings_for):
    from core.config import basemap_config
    cfg = basemap_config(settings_for())
    assert cfg["configured"] is False and cfg["url"] is None
    assert "CARTO" in cfg["attribution"] and "OpenStreetMap" in cfg["attribution"]


def test_basemap_url_with_key(settings_for):
    from core.config import basemap_config
    cfg = basemap_config(settings_for(CARTO_BASEMAP_KEY="abc123"))
    assert cfg["configured"] is True
    assert cfg["url"] == "https://basemaps.cartocdn.com/rastertiles/light_all/{z}/{x}/{y}{r}.png?key=abc123"


@pytest.mark.parametrize("raw,configured,suffix", [
    (" abc123\n", True, "?key=abc123"),
    ("none", False, None),
    ("   ", False, None),
    ("a b&c", True, "?key=a%20b%26c"),
])
def test_basemap_placeholder_and_whitespace(settings_for, raw, configured, suffix):
    from core.config import basemap_config
    cfg = basemap_config(settings_for(CARTO_BASEMAP_KEY=raw))
    assert cfg["configured"] is configured
    if suffix:
        assert cfg["url"].endswith(suffix)


def test_settings_derive_host_and_http_path_from_apps_env(settings_for):
    s = settings_for(DATABRICKS_HOST="https://example.cloud.databricks.com/", DATABRICKS_WAREHOUSE_ID="wh123")
    assert s.databricks_server_hostname == "example.cloud.databricks.com"
    assert s.databricks_http_path == "/sql/1.0/warehouses/wh123"


def test_init_includes_basemap(client):
    body = client(CARTO_BASEMAP_KEY="abc123").get("/api/init").json()
    assert body["basemap"]["configured"] is True


def test_health_reports_basemap(client):
    body = client().get("/api/health").json()
    assert body["basemap"] == "not_configured" and body["status"] == "healthy"


def test_chat_without_endpoint_returns_connect_message(client):
    from api.routes.agent import NOT_CONNECTED_MESSAGE
    r = client().post("/api/agent/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 200
    assert r.json() == {"success": False, "response": None, "error": NOT_CONNECTED_MESSAGE}


def test_agent_health_without_endpoint(client):
    r = client().get("/api/agent/health")
    assert r.status_code == 200
    assert r.json()["status"] == "unconfigured" and r.json()["endpoint"] is None


def test_agent_endpoint_none_placeholder_means_unset(client):
    from api.routes.agent import NOT_CONNECTED_MESSAGE
    r = client(DATABRICKS_AGENT_ENDPOINT="none").post(
        "/api/agent/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.json()["error"] == NOT_CONNECTED_MESSAGE
