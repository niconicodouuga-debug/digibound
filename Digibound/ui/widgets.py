"""Reusable widgets, dialogs and the background operation runner."""
import threading
import traceback

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import StringProperty, NumericProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.progressbar import ProgressBar
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from utils import CancelToken, Cancelled


class NeonButton(Button):
    pass


class GhostButton(Button):
    pass


class Heading(Label):
    pass


class Body(Label):
    pass


class Card(BoxLayout):
    pass


class Row(ButtonBehavior, BoxLayout):
    """Tappable list row with an icon, a title and two detail lines."""
    icon = StringProperty("")
    title = StringProperty("")
    line1 = StringProperty("")
    line2 = StringProperty("")


def vbox(spacing=10, padding=14):
    box = BoxLayout(orientation="vertical", spacing=dp(spacing), padding=dp(padding),
                    size_hint_y=None)
    box.bind(minimum_height=box.setter("height"))
    return box


def scrolled(box):
    view = ScrollView(do_scroll_x=False)
    view.add_widget(box)
    return view


def _sheet(title, width=0.92):
    sheet = ModalView(size_hint=(width, None), auto_dismiss=True, background="", background_color=(0, 0, 0, 0.8))
    root = Card(orientation="vertical", padding=dp(16), spacing=dp(10), size_hint_y=None)
    root.add_widget(Heading(text=title))
    return sheet, root


def _fit(sheet, root, max_height=0.85):
    from kivy.core.window import Window
    root.bind(minimum_height=lambda w, h: setattr(sheet, "height", min(h, Window.height * max_height)))
    root.height = root.minimum_height
    sheet.add_widget(root)


def message(title, text, buttons=None):
    """Show a scrollable message. buttons: list of (label, callback)."""
    sheet, root = _sheet(title)
    body = Body(text=text)
    body.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    body.bind(texture_size=lambda w, s: setattr(w, "height", s[1] + dp(10)))
    body.size_hint_y = None
    scroller = ScrollView(size_hint_y=None, height=dp(320), do_scroll_x=False)
    scroller.add_widget(body)
    root.add_widget(scroller)
    for label, callback in (buttons or []):
        root.add_widget(NeonButton(text=label, on_release=lambda *_a, cb=callback: (sheet.dismiss(), cb())))
    root.add_widget(GhostButton(text="Close", on_release=lambda *_a: sheet.dismiss()))
    root.size_hint_y = None
    root.bind(minimum_height=root.setter("height"))
    sheet.height = dp(560)
    sheet.add_widget(root)
    sheet.open()
    return sheet


def confirm(title, text, on_yes, yes_label="Continue"):
    sheet, root = _sheet(title)
    body = Body(text=text, size_hint_y=None)
    body.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    body.bind(texture_size=lambda w, s: setattr(w, "height", s[1]))
    root.add_widget(body)
    root.add_widget(NeonButton(text=yes_label, on_release=lambda *_a: (sheet.dismiss(), on_yes())))
    root.add_widget(GhostButton(text="Cancel", on_release=lambda *_a: sheet.dismiss()))
    _fit(sheet, root)
    sheet.open()


def choose(title, options, note=""):
    """Show a list of actions. options: list of (label, callback)."""
    sheet, root = _sheet(title)
    if note:
        body = Body(text=note, size_hint_y=None)
        body.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        body.bind(texture_size=lambda w, s: setattr(w, "height", s[1]))
        root.add_widget(body)
    for label, callback in options:
        root.add_widget(NeonButton(text=label, on_release=lambda *_a, cb=callback: (sheet.dismiss(), cb())))
    root.add_widget(GhostButton(text="Cancel", on_release=lambda *_a: sheet.dismiss()))
    _fit(sheet, root)
    sheet.open()


def ask_text(title, initial, on_done, hint=""):
    sheet, root = _sheet(title)
    field = TextInput(text=initial, hint_text=hint, multiline=False, size_hint_y=None, height=dp(48),
                      background_color=(0.08, 0.1, 0.2, 1), foreground_color=(1, 1, 1, 1),
                      cursor_color=(0.22, 1, 0.1, 1))
    root.add_widget(field)
    root.add_widget(NeonButton(text="Confirm", on_release=lambda *_a: (sheet.dismiss(), on_done(field.text.strip()))))
    root.add_widget(GhostButton(text="Cancel", on_release=lambda *_a: sheet.dismiss()))
    _fit(sheet, root)
    sheet.open()


class OperationDialog(ModalView):
    """Progress dialog showing real progress or an honest busy state when the total is unknown."""

    def __init__(self, title, cancellable=True, **kwargs):
        super().__init__(size_hint=(0.92, None), height=dp(250), auto_dismiss=False,
                         background="", background_color=(0, 0, 0, 0.85), **kwargs)
        self.on_cancel = None
        root = Card(orientation="vertical", padding=dp(16), spacing=dp(10))
        root.add_widget(Heading(text=title))
        self.status = Body(text="Starting...")
        self.status.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        root.add_widget(self.status)
        self.bar = ProgressBar(max=100, value=0, size_hint_y=None, height=dp(10))
        root.add_widget(self.bar)
        self.cancel_button = GhostButton(text="Cancel")
        self.cancel_button.bind(on_release=self._cancel)
        if cancellable:
            root.add_widget(self.cancel_button)
        self.add_widget(root)
        self._pulse = None

    def _cancel(self, *_args):
        self.cancel_button.disabled = True
        self.status.text = "Cancelling..."
        if self.on_cancel:
            self.on_cancel()

    def update(self, fraction, text):
        self.status.text = text
        if fraction is None:
            if self._pulse is None:
                self.bar.value = 100
                self._pulse = Animation(opacity=0.25, duration=0.7) + Animation(opacity=1, duration=0.7)
                self._pulse.repeat = True
                self._pulse.start(self.bar)
        else:
            if self._pulse is not None:
                self._pulse.cancel(self.bar)
                self._pulse = None
                self.bar.opacity = 1
            self.bar.value = max(0, min(1, fraction)) * 100


def run_operation(title, work, done=None, cancellable=True):
    """Run work(progress, cancel) on a thread. done(result, error) is called on the UI thread."""
    dialog = OperationDialog(title, cancellable)
    cancel = CancelToken()
    dialog.on_cancel = cancel.cancel
    dialog.open()

    def progress(fraction, text):
        Clock.schedule_once(lambda _dt: dialog.update(fraction, text))

    def target():
        result, error = None, None
        try:
            result = work(progress, cancel)
        except Cancelled as exc:
            error = exc
        except Exception as exc:
            traceback.print_exc()
            error = exc
        Clock.schedule_once(lambda _dt: _finish(result, error))

    def _finish(result, error):
        dialog.dismiss()
        if done:
            done(result, error)

    threading.Thread(target=target, daemon=True).start()
