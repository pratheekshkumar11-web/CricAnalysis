"""Permitted automated cricket data collection connector framework."""

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.schemas.ingestion import ConnectorDescriptor


def list_connectors() -> list[ConnectorDescriptor]:
    """Return modular automated connectors and their configuration status."""
    settings = get_settings()
    return [
        ConnectorDescriptor(
            key="cricsheet_archive",
            name="Cricsheet Permitted Archive Connector",
            provider="Cricsheet Open Data",
            configured=bool(settings.cricsheet_archive_base_url.strip()),
            license_note="Open cricket match archives; respects incremental hash caching and server rate limits.",
            configuration_hint="Set CRICSHEET_ARCHIVE_BASE_URL in .env to enable automated archive sync.",
        ),
        ConnectorDescriptor(
            key="licensed_cricket_api",
            name="Licensed Cricket Data API Adapter",
            provider=settings.cricket_api_provider or "Not configured",
            configured=bool(
                settings.cricket_api_base_url.strip() and settings.cricket_api_key.strip()
            ),
            license_note="Permitted commercial/official API feeds only; never scrapes restricted websites.",
            configuration_hint=(
                "Set CRICKET_API_PROVIDER, CRICKET_API_BASE_URL, and CRICKET_API_KEY in .env."
            ),
        ),
    ]


def validate_connector_ready(connector_key: str) -> ConnectorDescriptor:
    """Ensure connector exists and has valid credentials/configuration before syncing."""
    connectors = {c.key: c for c in list_connectors()}
    if connector_key not in connectors:
        raise AppError(
            f"Unknown automated connector '{connector_key}'.",
            code="UNKNOWN_CONNECTOR",
            status_code=404,
        )
    connector = connectors[connector_key]
    if not connector.configured:
        raise AppError(
            f"Connector '{connector.name}' is not configured. {connector.configuration_hint}",
            code="CONNECTOR_NOT_CONFIGURED",
            status_code=400,
        )
    return connector
