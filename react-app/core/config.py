"""Environment configuration for the Site-IQ app."""
import os
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import quote

CARTO_TILE_URL = "https://basemaps.cartocdn.com/rastertiles/light_all/{z}/{x}/{y}{r}.png"
CARTO_ATTRIBUTION = (
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors '
    '&copy; <a href="https://carto.com/attributions">CARTO</a>'
)
# Values that mean "not set": app env entries need a value, so "none" stands in for blank.
_PLACEHOLDER_KEYS = {"", "none"}


@dataclass
class Settings:
    """Application settings loaded from environment variables."""

    # Databricks connection (Databricks Apps injects DATABRICKS_HOST and the client credentials)
    databricks_server_hostname: str = ""
    databricks_http_path: str = ""
    databricks_token: str = ""  # For local development only
    databricks_client_id: str = ""  # Service Principal
    databricks_client_secret: str = ""  # Service Principal

    # Catalog and schemas
    databricks_catalog: str = "main"
    databricks_gold_schema: str = "site_iq_gold"
    databricks_silver_schema: str = "site_iq_silver"
    databricks_bronze_schema: str = "site_iq_bronze"

    # External table references (full 3-part names)
    customer_pins_table: str = ""

    # Optional integrations
    carto_basemap_key: str = ""
    agent_endpoint: str = ""

    def __post_init__(self):
        """Load values from environment variables."""
        host = os.getenv("DATABRICKS_SERVER_HOSTNAME") or os.getenv("DATABRICKS_HOST", "")
        self.databricks_server_hostname = host.removeprefix("https://").removeprefix("http://").rstrip("/")

        warehouse_id = os.getenv("DATABRICKS_WAREHOUSE_ID", "").strip()
        self.databricks_http_path = os.getenv("DATABRICKS_HTTP_PATH") or (
            f"/sql/1.0/warehouses/{warehouse_id}" if warehouse_id else ""
        )
        self.databricks_token = os.getenv("DATABRICKS_TOKEN", "")
        self.databricks_client_id = os.getenv("DATABRICKS_CLIENT_ID", "")
        self.databricks_client_secret = os.getenv("DATABRICKS_CLIENT_SECRET", "")

        self.databricks_catalog = os.getenv("DATABRICKS_CATALOG", "main")
        self.databricks_gold_schema = os.getenv("DATABRICKS_GOLD_SCHEMA", "site_iq_gold")
        self.databricks_silver_schema = os.getenv("DATABRICKS_SILVER_SCHEMA", "site_iq_silver")
        self.databricks_bronze_schema = os.getenv("DATABRICKS_BRONZE_SCHEMA", "site_iq_bronze")

        self.customer_pins_table = os.getenv("DATABRICKS_CUSTOMER_PINS_TABLE", "")

        self.carto_basemap_key = os.getenv("CARTO_BASEMAP_KEY", "").strip()
        agent_endpoint = os.getenv("DATABRICKS_AGENT_ENDPOINT", "").strip()
        self.agent_endpoint = "" if agent_endpoint.lower() in _PLACEHOLDER_KEYS else agent_endpoint

    @property
    def is_service_principal(self) -> bool:
        """Check if running with Service Principal authentication."""
        return bool(self.databricks_client_id and self.databricks_client_secret)

    @property
    def basemap_configured(self) -> bool:
        return self.carto_basemap_key.lower() not in _PLACEHOLDER_KEYS

    @property
    def gold_table_prefix(self) -> str:
        """Return fully qualified prefix for gold tables."""
        return f"{self.databricks_catalog}.{self.databricks_gold_schema}"

    @property
    def silver_table_prefix(self) -> str:
        """Return fully qualified prefix for silver tables."""
        return f"{self.databricks_catalog}.{self.databricks_silver_schema}"

    @property
    def bronze_table_prefix(self) -> str:
        """Return fully qualified prefix for bronze tables."""
        return f"{self.databricks_catalog}.{self.databricks_bronze_schema}"


def basemap_config(settings: Settings) -> dict:
    """Basemap tiles for the frontend; url is None when no CARTO key is set."""
    if not settings.basemap_configured:
        return {"configured": False, "url": None, "attribution": CARTO_ATTRIBUTION}
    key = quote(settings.carto_basemap_key, safe="")
    return {"configured": True, "url": f"{CARTO_TILE_URL}?key={key}", "attribution": CARTO_ATTRIBUTION}


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
