"""Plugins a protocol can use to extend its session.

Each plugin lives in its own module. To add one, write the module and export it here.
"""

from bpod_rig.plugins.base import Plugin
from bpod_rig.plugins.control import Control, ControlClient
from bpod_rig.plugins.parameters import Parameters, ParametersClient

__all__ = [
    "Control",
    "ControlClient",
    "Parameters",
    "ParametersClient",
    "Plugin",
]
