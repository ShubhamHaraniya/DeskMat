"""Plugin loading. Plugin authors import deskmat.plugin instead."""
from .manager import PluginManager, PluginSource

__all__ = ["PluginManager", "PluginSource"]
