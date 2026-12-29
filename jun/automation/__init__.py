"""Permission-controlled computer automation for JUN."""

from jun.automation.file_manager import FileManager
from jun.automation.permissions import PermissionDeniedError, PermissionManager

__all__ = ["FileManager", "PermissionDeniedError", "PermissionManager"]
