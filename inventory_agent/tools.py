"""Factory exports for LangChain model-facing tools."""

from .service import InventoryService, get_service_from_env


def build_model_tools(service: InventoryService | None = None):
    """Create only the approved model tools; reset/receive/advance stay notebook-only."""
    return (service or get_service_from_env()).model_tools()
