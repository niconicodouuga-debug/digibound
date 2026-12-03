"""Thin layer over the Android SDK (through Pyjnius). Everything degrades gracefully off device."""
from . import core, intents, installer, picker, root

__all__ = ["core", "intents", "installer", "picker", "root"]
