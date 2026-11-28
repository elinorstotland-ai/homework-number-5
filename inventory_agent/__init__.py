"""Deterministic inventory-agent tools for the Stage 1 demo."""

from .service import InventoryService, get_service_from_env

__all__ = ["InventoryService", "get_service_from_env"]
