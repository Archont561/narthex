"""Project-domain models owned by the ``narthex-tools`` distribution."""

from .assets import Asset, AssetProvider, AssetRegistry
from .loader import load_project, read_project
from .models import AssetSpec, FileOwnership, GeneratedFile, LayoutExpectation, NarthexProject, ProjectValidationError, SettingsSpec
from .projection import LayoutIssue, LayoutIssueKind, LayoutProjection, LayoutReport, ProjectedFile, project_layout, validate_layout

__all__ = [
    "Asset",
    "AssetProvider",
    "AssetRegistry",
    "AssetSpec",
    "FileOwnership",
    "GeneratedFile",
    "LayoutExpectation",
    "LayoutIssue",
    "LayoutIssueKind",
    "LayoutProjection",
    "LayoutReport",
    "NarthexProject",
    "ProjectValidationError",
    "ProjectedFile",
    "SettingsSpec",
    "load_project",
    "project_layout",
    "read_project",
    "validate_layout",
]
