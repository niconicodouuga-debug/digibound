"""Kivy application entry."""
import os

from kivy.app import App
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.uix.screenmanager import FadeTransition, ScreenManager

from androidbridge import core

from . import widgets  # noqa: F401  (registers widget classes before the KV file loads)
from .screens import (ApkManagerScreen, AppsScreen, BackupsScreen, ClonesScreen, DetailScreen, HistoryScreen,
                      HomeScreen, SettingsScreen, SyncScreen)


class DigiboundApp(App):
    title = "Digibound"
    icon = "assets/icon.png"

    def build(self):
        Window.clearcolor = (0.015, 0.02, 0.06, 1)
        Builder.load_file(os.path.join(os.path.dirname(__file__), "digibound.kv"))
        core.request_storage_permissions()
        manager = ScreenManager(transition=FadeTransition(duration=0.18))
        for name, cls in (("home", HomeScreen), ("apps", AppsScreen), ("detail", DetailScreen),
                          ("clones", ClonesScreen), ("apks", ApkManagerScreen), ("sync", SyncScreen),
                          ("backups", BackupsScreen), ("history", HistoryScreen), ("settings", SettingsScreen)):
            manager.add_widget(cls(name=name))
        Window.bind(on_keyboard=self.on_key)
        return manager

    def on_key(self, _window, key, *_args):
        if key == 27 and self.root.current != "home":
            self.root.current = "apps" if self.root.current == "detail" else "home"
            return True
        return False
