"""Digibound screens. Every button calls a real operation from the feature modules."""
import os
import threading

from kivy.clock import Clock
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.recycleboxlayout import RecycleBoxLayout
from kivy.uix.recycleview import RecycleView
from kivy.uix.screenmanager import Screen
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

import settings
from androidbridge import core, intents, installer, picker, root
from apkconverter import FORMAT_SPLIT, FORMAT_UNIVERSAL, convert_to_apk
from apkmanager import (check_integrity, import_paths, inspect_files, install_files, list_imports,
                        remove_import)
from appcloner import CloneError, create_clone, registry
from appscanner import icon_path, scan_installed
from backupmanager import (create_apk_backup, create_data_backup, delete_backup, export_backup, list_backups,
                           rename_backup, restore_apk_backup, restore_data_backup)
from datasync import analyze, rootdata, synchronize_current_data
from splitmanager import bundle_apks, classify
from utils import dir_size, history, human_size, safe_filename, subdir, unique_path
from .widgets import (Body, GhostButton, Heading, NeonButton, Row, ask_text, choose, confirm, message,
                      run_operation, scrolled, vbox)

NEON = (0.22, 1, 0.1, 1)
APPS = []  # cache of the last scan


def ui(fn, *args):
    Clock.schedule_once(lambda _dt: fn(*args))


def guarded(action):
    """Run an Android action and show a readable message instead of crashing."""
    try:
        return action()
    except rootdata.RootRequired as exc:
        message("Root Access Required", str(exc))
    except PermissionError as exc:
        message("Permission Required", str(exc), [("Open Install Settings", intents.open_install_settings)]
                if "Install Unknown Apps" in str(exc) else None)
    except Exception as exc:
        message("Operation Failed", f"{type(exc).__name__}: {exc}")


def install_with_feedback(paths, label, operation):
    """Hand packages to the Android installer and report the real result."""
    def listener(success, text):
        history.add(label, operation, "Completed" if success else "Failed", error="" if success else text)
        ui(message, "Installation Completed" if success else "Installation Failed",
           f"{label}: {'installed successfully.' if success else text}")
    def start():
        if not core.can_install_packages():
            raise PermissionError("Allow 'Install Unknown Apps' for Digibound first.")
        install_files(paths, listener)
        message("Confirm Installation", "Android is asking for confirmation. Follow the system dialog to finish.")
    guarded(start)


class PageScreen(Screen):
    title_text = ""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root_box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        header = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        back = GhostButton(text="Back", size_hint_x=None, width=dp(80), height=dp(44))
        back.bind(on_release=lambda *_a: self.go("home"))
        header.add_widget(back)
        header.add_widget(Heading(text=self.title_text))
        root_box.add_widget(header)
        self.content = BoxLayout(orientation="vertical", spacing=dp(8))
        root_box.add_widget(self.content)
        self.add_widget(root_box)

    def go(self, name):
        self.manager.current = name

    def fill(self, widgets):
        self.content.clear_widgets()
        box = vbox()
        for widget in widgets:
            box.add_widget(widget)
        self.content.add_widget(scrolled(box))


class Logo(Widget):
    def __init__(self, **kwargs):
        super().__init__(size_hint=(None, None), size=(dp(96), dp(96)), **kwargs)
        self.bind(pos=self.draw, size=self.draw)

    def draw(self, *_args):
        self.canvas.clear()
        with self.canvas:
            Color(*NEON)
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(22)), width=2.2)
            for shift in (0, dp(22)):
                Line(points=[self.x + dp(26) + shift, self.y + dp(28), self.x + dp(48) + shift, self.center_y,
                             self.x + dp(26) + shift, self.y + self.height - dp(28)], width=3)


class HomeScreen(PageScreen):
    title_text = ""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        parent = self.content.parent
        parent.clear_widgets()  # the home page has no back header
        box = vbox(spacing=12, padding=16)
        logo_row = BoxLayout(size_hint_y=None, height=dp(110))
        logo_row.add_widget(Widget())
        self.logo = Logo()
        logo_row.add_widget(self.logo)
        logo_row.add_widget(Widget())
        box.add_widget(logo_row)
        title = Heading(text="Digibound", font_size="34sp", halign="center", height=dp(54))
        box.add_widget(title)
        box.add_widget(Body(text="Android Application Converter, Cloner & Data Manager", halign="center",
                            size_hint_y=None, height=dp(28), font_size="13sp"))
        self.status = Body(text="Reading device status...", halign="center", size_hint_y=None, height=dp(40),
                           font_size="13sp", color=NEON)
        box.add_widget(self.status)
        for label, target in (("Select Application", "apps"), ("My Clones", "clones"), ("APK Manager", "apks"),
                              ("Data Synchronization", "sync"), ("Backup Manager", "backups"),
                              ("Operation History", "history"), ("Settings", "settings")):
            box.add_widget(NeonButton(text=label, on_release=lambda _b, t=target: self.go(t)))
        parent.add_widget(scrolled(box))

    def on_enter(self, *_args):
        from kivy.animation import Animation
        Animation.cancel_all(self.logo)
        self.logo.opacity = 0.4
        Animation(opacity=1, duration=1.0).start(self.logo)
        self.refresh_status()

    def refresh_status(self):
        def work():
            count = len(APPS) or len(scan_installed())
            return count
        def done(count):
            self.status.text = f"Free Storage: {human_size(core.free_storage())}   |   Installed Applications: {count}"
        def runner():
            try:
                count = work()
            except Exception:
                count = 0
            ui(done, count)
        threading.Thread(target=runner, daemon=True).start()


class AppsScreen(PageScreen):
    title_text = "Select Application"
    pick_callback = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.search = TextInput(hint_text="Search Applications", multiline=False, size_hint_y=None, height=dp(44),
                                background_color=(0.08, 0.1, 0.2, 1), foreground_color=(1, 1, 1, 1),
                                hint_text_color=(0.6, 0.65, 0.8, 1), cursor_color=NEON)
        self.search.bind(text=lambda *_a: self.apply())
        self.content.add_widget(self.search)
        controls = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        self.filter = Spinner(text="User Apps", values=("All", "User Apps", "System Apps", "Recent"),
                              background_normal="", background_color=(0.08, 0.1, 0.2, 1), color=NEON)
        self.filter.bind(text=lambda *_a: self.apply())
        self.sort_button = GhostButton(text="A To Z", height=dp(44), size_hint_x=None, width=dp(86))
        self.sort_button.bind(on_release=self.toggle_sort)
        refresh = GhostButton(text="Refresh", height=dp(44), size_hint_x=None, width=dp(90))
        refresh.bind(on_release=lambda *_a: self.reload())
        for widget in (self.filter, self.sort_button, refresh):
            controls.add_widget(widget)
        self.content.add_widget(controls)
        self.view = RecycleView(viewclass="AppRow")
        layout = RecycleBoxLayout(default_size=(None, dp(78)), default_size_hint=(1, None), size_hint_y=None,
                                  orientation="vertical", spacing=dp(4))
        layout.bind(minimum_height=layout.setter("height"))
        self.view.add_widget(layout)
        self.content.add_widget(self.view)
        self.ascending = bool(settings.get("sort_ascending"))
        self.sort_button.text = "A To Z" if self.ascending else "Z To A"

    def on_enter(self, *_args):
        if self.pick_callback:
            self.filter.text = "User Apps"
        if not APPS:
            self.reload()
        else:
            self.apply()

    def toggle_sort(self, *_args):
        self.ascending = not self.ascending
        settings.put("sort_ascending", self.ascending)
        self.sort_button.text = "A To Z" if self.ascending else "Z To A"
        self.apply()

    def reload(self):
        def work(progress, cancel):
            return scan_installed(progress, cancel)
        def done(result, error):
            if error:
                message("Scan Failed", str(error))
                return
            APPS[:] = result
            self.apply()
            self.cache_icons()
        run_operation("Scanning Installed Applications", work, done)

    def cache_icons(self):
        def worker():
            for app in list(APPS):
                icon_path(app.package)
            ui(self.apply)
        threading.Thread(target=worker, daemon=True).start()

    def apply(self):
        query = self.search.text.strip().lower()
        mode = self.filter.text
        recent = settings.get("recent")
        apps = APPS
        if mode == "User Apps":
            apps = [a for a in apps if not a.is_system]
        elif mode == "System Apps":
            apps = [a for a in apps if a.is_system]
        elif mode == "Recent":
            apps = [a for a in (next((x for x in APPS if x.package == p), None) for p in recent) if a]
        if query:
            apps = [a for a in apps if query in a.label.lower() or query in a.package.lower()]
        if mode != "Recent":
            apps = sorted(apps, key=lambda a: a.label.lower(), reverse=not self.ascending)
        self.view.data = [{
            "title": a.label, "package": a.package,
            "line1": f"{a.package}",
            "line2": f"v{a.version_name} ({a.version_code})  |  {human_size(a.size)}" + ("  |  Split" if a.is_split else ""),
            "icon": os.path.join(subdir("icons"), a.package + ".png")
            if os.path.exists(os.path.join(subdir("icons"), a.package + ".png")) else "",
        } for a in apps]
        self.view.refresh_from_data()

    def open_package(self, package):
        app = next((a for a in APPS if a.package == package), None)
        if app is None:
            return
        if self.pick_callback:
            callback, self.pick_callback = self.pick_callback, None
            callback(app)
            return
        settings.add_recent(package)
        detail = self.manager.get_screen("detail")
        detail.show(app)
        self.go("detail")


class DetailScreen(PageScreen):
    title_text = "Application"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app_info = None
        self.back_to = "apps"

    def go(self, name):
        self.manager.current = "apps" if name == "home" else name

    def show(self, app):
        self.app_info = app
        header = BoxLayout(size_hint_y=None, height=dp(90), spacing=dp(12))
        header.add_widget(Image(source=icon_path(app.package), size_hint_x=None, width=dp(80)))
        names = BoxLayout(orientation="vertical")
        names.add_widget(Heading(text=app.label))
        names.add_widget(Body(text=app.package, font_size="12sp", color=(0.7, 0.75, 0.85, 1)))
        header.add_widget(names)
        info = Body(text=(f"Version: {app.version_name} ({app.version_code})\nApproximate Size: {human_size(app.size)}\n"
                          f"Layout: {'Split APK (' + str(len(app.apk_paths)) + ' files)' if app.is_split else 'Single APK'}\n"
                          f"Type: {'System Application' if app.is_system else 'User Application'}"),
                    size_hint_y=None)
        info.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        info.bind(texture_size=lambda w, s: setattr(w, "height", s[1] + dp(8)))
        buttons = [("Convert To APK", self.convert), ("Duplicate Application", self.duplicate),
                   ("Inspect Package", self.inspect), ("Backup APK Files", self.backup_apk),
                   ("Backup Private Data (Root)", self.backup_data), ("Open Application", self.launch)]
        self.fill([header, info] + [NeonButton(text=t, on_release=lambda _b, f=f: f()) for t, f in buttons])

    def convert(self):
        app = self.app_info
        if app.is_split:
            choose("Choose Export Format", [
                (FORMAT_SPLIT, lambda: self._convert(FORMAT_SPLIT)),
                (FORMAT_UNIVERSAL, lambda: self._convert(FORMAT_UNIVERSAL))],
                note="This application uses split APKs. The Original Split Package keeps every file. "
                     "Universal APK is only produced when it is safe, and is refused otherwise.")
        else:
            self._convert(None)

    def _convert(self, export_format):
        app = self.app_info
        def work(progress, cancel):
            return convert_to_apk(app, export_format, progress, cancel)
        def done(result, error):
            if error:
                history.add(app.label, "Convert To APK", "Failed", error=str(error))
                message("Conversion Failed", str(error))
                return
            history.add(app.label, "Convert To APK", "Completed", result.location)
            message("Conversion Completed", result.describe(), [
                ("Share", lambda: guarded(lambda: intents.share_files(result.files))),
                ("Open Folder", lambda: guarded(lambda: intents.open_folder(result.location)
                                               or message("Export Location", result.location))),
                ("Export Again", self.convert)])
        run_operation("Converting To APK", work, done)

    def duplicate(self):
        app = self.app_info
        confirm("Duplicate Application",
                "Digibound will create a repackaged copy with a new package name, sign it with a Digibound key and "
                "install it as a separate application with its own data. The original is never touched.\n\n"
                "Some apps that verify their signature or use Play Integrity may refuse to run as a clone. "
                "Google sign-in usually does not work in clones.",
                lambda: ask_text("Clone Name", f"{app.label} Clone", self._clone))

    def _clone(self, name):
        app = self.app_info
        def work(progress, cancel):
            return create_clone(app, name, progress, cancel)
        def done(result, error):
            if error:
                history.add(app.label, "Duplicate Application", "Failed", error=str(error))
                message("Duplication Failed", str(error))
                return
            record, paths = result
            history.add(app.label, "Duplicate Application", "Package Prepared", record["apk_dir"])
            install_with_feedback(paths, record["name"], "Install Clone")
        run_operation("Creating Clone", work, done)

    def inspect(self):
        app = self.app_info
        run_operation("Inspecting Package", lambda p, c: inspect_files(app.apk_paths),
                      lambda r, e: message("Package Details", r.describe()) if not e else message("Inspection Failed", str(e)),
                      cancellable=False)

    def backup_apk(self):
        app = self.app_info
        def done(entry, error):
            history.add(app.label, "Backup APK Files", "Failed" if error else "Completed",
                        "" if error else entry["path"], str(error or ""))
            message("Backup Failed" if error else "Backup Created", str(error) if error else
                    f"{entry['name']}\nSize: {human_size(entry['size'])}")
        run_operation("Creating Backup", lambda p, c: create_apk_backup(app, "Original", p, c), done)

    def backup_data(self):
        app = self.app_info
        def done(entry, error):
            history.add(app.label, "Backup Private Data", "Failed" if error else "Completed", error=str(error or ""))
            if isinstance(error, rootdata.RootRequired):
                message("Root Access Required", str(error))
            else:
                message("Backup Failed" if error else "Backup Created", str(error) if error else entry["name"])
        run_operation("Creating Data Backup", lambda p, c: create_data_backup(app.package, app.label, "Original", p), done,
                      cancellable=False)

    def launch(self):
        guarded(lambda: intents.launch_package(self.app_info.package) or message("Cannot Open", "This app has no launcher."))


class ClonesScreen(PageScreen):
    title_text = "My Clones"

    def on_enter(self, *_args):
        self.refresh()

    def refresh(self):
        rows = []
        for record in registry.list_clones():
            installed = intents.is_installed(record["package"]) if core.ON_ANDROID else False
            if record.get("pending_delete") and not installed:
                registry.remove(record["package"])
                continue
            status = "Installed" if installed else "Not Installed"
            icon = record.get("icon") or icon_path(record["package"] if installed else record["original_package"])
            row = Row(icon=icon, title=record["name"], line1=f"{record['original_label']}  |  {record['package']}",
                      line2=f"v{record['version_name']}  |  {record['created']}  |  "
                            f"{human_size(registry.storage_used(record))}  |  {status}")
            row.bind(on_release=lambda _r, rec=record, ok=installed: self.actions(rec, ok))
            rows.append(row)
        if not rows:
            rows = [Body(text="No clones yet. Select an application and choose Duplicate Application.",
                         size_hint_y=None, height=dp(60))]
        self.fill(rows)

    def actions(self, record, installed):
        options = [("Open", lambda: guarded(lambda: intents.launch_package(record["package"]))) if installed
                   else ("Install", lambda: self.reinstall(record)),
                   ("Rename", lambda: ask_text("Rename Clone", record["name"], lambda n: self.rename(record, n))),
                   ("Change Icon", lambda: self.change_icon(record)),
                   ("Export APK", lambda: self.export(record)),
                   ("Backup Data", lambda: self.backup_data(record)),
                   ("Restore Data", lambda: self.restore_data(record)),
                   ("Synchronize Data", lambda: self.sync_data(record)),
                   ("Delete Clone", lambda: self.delete(record, installed))]
        choose(record["name"], options)

    def apk_files(self, record):
        folder = record["apk_dir"]
        return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".apk"))

    def reinstall(self, record):
        install_with_feedback(self.apk_files(record), record["name"], "Install Clone")

    def rename(self, record, name):
        if name:
            registry.update(record["package"], name=name)
            self.refresh()

    def change_icon(self, record):
        dest = os.path.join(subdir("workspace"), "icons-picked")
        def picked(paths, error):
            if error or not paths:
                return
            target = os.path.join(subdir("icons"), "custom-" + safe_filename(record["package"]) + ".png")
            os.replace(paths[0], target)
            registry.update(record["package"], icon=target)
            def finish(_dt):
                ok = guarded(lambda: intents.pin_shortcut(record["package"], record["name"], target))
                message("Icon Updated", "A launcher shortcut with the new name and icon was requested. Confirm it in the "
                        "Android dialog." if ok else "The icon was saved in Digibound. Your launcher did not accept a "
                        "pinned shortcut, so the home screen icon is unchanged.")
                self.refresh()
            Clock.schedule_once(finish)
        guarded(lambda: picker.pick_files(dest, picked, multiple=False))

    def export(self, record):
        def work(progress, cancel):
            import settings as s
            folder, note = s.export_directory()
            files = self.apk_files(record)
            if len(files) == 1:
                target = unique_path(os.path.join(folder, safe_filename(record["name"]) + ".apk"))
                from utils import copy_file
                copy_file(files[0], target, progress, cancel, "Exporting clone APK...")
            else:
                target = unique_path(os.path.join(folder, safe_filename(record["name"]) + ".apks"))
                bundle_apks(classify(files), target, {"package": record["package"]}, progress, cancel)
            return target, note
        def done(result, error):
            history.add(record["name"], "Export Clone APK", "Failed" if error else "Completed",
                        "" if error else result[0], str(error or ""))
            if error:
                message("Export Failed", str(error))
            else:
                message("Export Completed", result[0] + ("\n\n" + result[1] if result[1] else ""),
                        [("Share", lambda: guarded(lambda: intents.share_files([result[0]])))])
        run_operation("Exporting Clone", work, done)

    def backup_data(self, record):
        def done(entry, error):
            history.add(record["name"], "Backup Clone Data", "Failed" if error else "Completed", error=str(error or ""))
            message("Backup Failed" if error else "Backup Created", str(error) if error else entry["name"])
        run_operation("Creating Data Backup", lambda p, c: create_data_backup(record["package"], record["name"], "Clone", p),
                      done, cancellable=False)

    def restore_data(self, record):
        options = [b for b in list_backups() if b["kind"] == "Data Backup"
                   and b["package"] in (record["package"], record["original_package"])]
        if not options:
            message("No Data Backups", "Create a data backup of this clone or its original first. Data backups need root.")
            return
        def restore(entry):
            confirm("Restore Data", f"Restore '{entry['name']}' into {record['name']}? Current clone data is backed up first.",
                    lambda: run_operation("Restoring Data", lambda p, c: self._restore(entry, record), self._restored,
                                          cancellable=False))
        choose("Choose Backup", [(b["name"], lambda b=b: restore(b)) for b in options])

    def _restore(self, entry, record):
        create_data_backup(record["package"], record["name"], "Clone")
        restore_data_backup(entry, record["package"])
        return True

    def _restored(self, _result, error):
        message("Restore Failed" if error else "Restore Completed", str(error) if error else "Data restored.")

    def sync_data(self, record):
        def go():
            def work(progress, cancel):
                progress(None, "Backing up the clone before synchronizing...")
                create_data_backup(record["package"], record["name"], "Clone")
                progress(None, "Synchronizing data from the original application...")
                rootdata.transfer(record["original_package"], record["package"], subdir("workspace"))
                return True
            def done(_r, error):
                history.add(record["name"], "Synchronize Data", "Failed" if error else "Completed", error=str(error or ""))
                message("Synchronization Failed" if error else "Synchronization Completed",
                        str(error) if error else "The original's data now exists in the clone.")
            run_operation("Synchronizing Data", work, done, cancellable=False)
        confirm("Synchronize Data", f"Copy the private data of {record['original_label']} into {record['name']}? "
                "This needs root. A backup of the clone is created first.", go)

    def delete(self, record, installed):
        def go():
            if installed:
                registry.update(record["package"], pending_delete=True)
                guarded(lambda: intents.uninstall_package(record["package"]))
            else:
                registry.remove(record["package"])
                self.refresh()
            history.add(record["name"], "Delete Clone", "Requested")
        confirm("Delete Clone", "Only this clone and its data will be removed. The original application is not touched.",
                go, "Delete")


class ApkManagerScreen(PageScreen):
    title_text = "APK Manager"

    def on_enter(self, *_args):
        self.refresh()

    def refresh(self):
        widgets = [NeonButton(text="Import APK Files", on_release=lambda *_a: self.import_files()),
                   GhostButton(text="Browse Installed Applications", on_release=lambda *_a: self.go("apps")),
                   Heading(text="Imported Packages")]
        entries = list_imports()
        for name, folder, apks in entries:
            row = Row(icon="", title=name, line1=f"{len(apks)} file(s)", line2=human_size(sum(os.path.getsize(a) for a in apks)))
            row.bind(on_release=lambda _r, n=name, f=folder, a=apks: self.actions(n, f, a))
            widgets.append(row)
        if not entries:
            widgets.append(Body(text="Nothing imported yet. Split packages (.apks, .xapk, .apkm) are extracted automatically.",
                                size_hint_y=None, height=dp(60)))
        widgets.append(Heading(text="Exported Files"))
        folder, _note = settings.export_directory()
        files = sorted(f for f in os.listdir(folder) if f.endswith((".apk", ".apks"))) if os.path.isdir(folder) else []
        for name in files:
            path = os.path.join(folder, name)
            row = Row(icon="", title=name, line1=human_size(os.path.getsize(path)), line2=folder)
            row.bind(on_release=lambda _r, p=path: choose(os.path.basename(p), [
                ("Share", lambda: guarded(lambda: intents.share_files([p]))),
                ("Delete", lambda: confirm("Delete Export", p, lambda: (os.remove(p), self.refresh()), "Delete"))]))
            widgets.append(row)
        self.fill(widgets)

    def import_files(self):
        dest = os.path.join(subdir("workspace"), "picked")
        def picked(paths, error):
            ui(self._picked, paths, error)
        guarded(lambda: picker.pick_files(dest, picked))

    def _picked(self, paths, error):
        if error:
            message("Import Failed", error)
            return
        if not paths:
            return
        def done(result, err):
            history.add(", ".join(os.path.basename(p) for p in paths), "Import APK", "Failed" if err else "Completed",
                        error=str(err or ""))
            if err:
                message("Import Failed", str(err))
            self.refresh()
        run_operation("Importing Packages", lambda p, c: import_paths(paths, p, c), done)

    def actions(self, name, folder, apks):
        choose(name, [("Inspect Package", lambda: self.inspect(name, apks)),
                      ("Install Package", lambda: install_with_feedback(apks, name, "Install Package")),
                      ("Export Copy", lambda: self.export(name, apks)),
                      ("Delete Import", lambda: confirm("Delete Import", f"Remove {name} from Digibound?",
                                                       lambda: (remove_import(folder), self.refresh()), "Delete"))])

    def inspect(self, name, apks):
        run_operation("Inspecting Package", lambda p, c: inspect_files(apks),
                      lambda r, e: message("Package Details", r.describe()) if not e else message("Inspection Failed", str(e)),
                      cancellable=False)

    def export(self, name, apks):
        def work(progress, cancel):
            folder, _note = settings.export_directory()
            if len(apks) == 1:
                from utils import copy_file
                return copy_file(apks[0], unique_path(os.path.join(folder, os.path.basename(apks[0]))), progress, cancel)
            return bundle_apks(classify(apks), unique_path(os.path.join(folder, safe_filename(name) + ".apks")), {}, progress, cancel)
        run_operation("Exporting Package", work,
                      lambda r, e: message("Export Failed", str(e)) if e else message("Export Completed", r))


class SyncScreen(PageScreen):
    title_text = "Data Synchronization"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.selected = None

    def on_enter(self, *_args):
        self.render("Import or choose a newer APK of an installed application. Digibound checks package identity, "
                    "signing certificate and version, then uses Android's normal update so existing data is kept.")

    def render(self, text, can_sync=False):
        info = Body(text=text, size_hint_y=None)
        info.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        info.bind(texture_size=lambda w, s: setattr(w, "height", s[1] + dp(8)))
        go = NeonButton(text="Synchronize Current Data", disabled=not can_sync,
                        on_release=lambda *_a: self.synchronize())
        self.fill([NeonButton(text="Import Newer APK", on_release=lambda *_a: self.import_files()),
                   GhostButton(text="Choose Imported Package", on_release=lambda *_a: self.choose_import()),
                   info, go])

    def import_files(self):
        screen = self.manager.get_screen("apks")
        screen.import_files()
        message("Import Started", "After importing, return here and choose the imported package.")

    def choose_import(self):
        entries = list_imports()
        if not entries:
            message("No Imported Packages", "Import an APK first.")
            return
        choose("Choose Package", [(name, lambda n=name, a=apks: self.analyze(n, a))
                                  for name, _folder, apks in entries])

    def analyze(self, name, apks):
        def work(progress, cancel):
            progress(None, "Checking package identity, certificate and version...")
            report = inspect_files(apks)
            return report, analyze(report)
        def done(result, error):
            if error:
                message("Analysis Failed", str(error))
                return
            report, verdict = result
            self.selected = (name, apks, report)
            self.render(f"{verdict.title}\n\n{verdict.detail}\n\nPackage: {report.package}\n"
                        f"Version: {report.version_name} ({report.version_code})", verdict.compatible)
        run_operation("Analyzing Package", work, done, cancellable=False)

    def synchronize(self):
        name, apks, report = self.selected
        def go():
            def listener(success, text):
                history.add(report.package, "Synchronize Current Data", "Completed" if success else "Failed",
                            error="" if success else text)
                ui(message, "Synchronization Completed" if success else "Synchronization Failed",
                   "The update was installed and the existing data was preserved." if success else text)
            def work(progress, cancel):
                return synchronize_current_data(report, apks, listener, progress, cancel)
            def done(result, error):
                if error:
                    history.add(report.package, "Synchronize Current Data", "Failed", error=str(error))
                    message("Synchronization Failed", str(error))
                else:
                    message("Confirm Update", result + "\n\nFinish the update in the Android dialog.")
            if not core.can_install_packages():
                message("Permission Required", "Allow 'Install Unknown Apps' for Digibound first.",
                        [("Open Install Settings", intents.open_install_settings)])
                return
            run_operation("Synchronizing Data", work, done)
        confirm("Synchronize Current Data", "A backup of the installed app is created first. Nothing is erased. "
                "Android then applies a normal update that keeps the data.", go)


class BackupsScreen(PageScreen):
    title_text = "Backup Manager"

    def on_enter(self, *_args):
        self.refresh()

    def refresh(self):
        widgets = [NeonButton(text="Create Backup", on_release=lambda *_a: self.create())]
        entries = list_backups()
        for entry in entries:
            row = Row(icon=icon_path(entry["package"]), title=entry["name"], line1=f"{entry['kind']}  |  {entry['label']}",
                      line2=f"{human_size(entry['size'])}  |  {entry['created']}  |  {entry['source']}")
            row.bind(on_release=lambda _r, e=entry: self.actions(e))
            widgets.append(row)
        if not entries:
            widgets.append(Body(text="No backups yet.", size_hint_y=None, height=dp(40)))
        self.fill(widgets)

    def create(self):
        apps = self.manager.get_screen("apps")
        def picked(app):
            self.manager.current = "backups"
            def done(entry, error):
                history.add(app.label, "Create Backup", "Failed" if error else "Completed", error=str(error or ""))
                message("Backup Failed", str(error)) if error else self.refresh()
            run_operation("Creating Backup", lambda p, c: create_apk_backup(app, "Original", p, c), done)
        apps.pick_callback = picked
        self.go("apps")

    def actions(self, entry):
        options = [("Restore", lambda: self.restore(entry)),
                   ("Rename", lambda: ask_text("Rename Backup", entry["name"], lambda n: (rename_backup(entry["id"], n), self.refresh()))),
                   ("Export", lambda: self.export(entry)),
                   ("Delete", lambda: confirm("Delete Backup", entry["name"], lambda: (delete_backup(entry["id"]), self.refresh()), "Delete"))]
        choose(entry["name"], options)

    def restore(self, entry):
        if entry["kind"] == "Data Backup":
            confirm("Restore Data", "This replaces current private data and needs root. Create a fresh backup first if unsure.",
                    lambda: run_operation("Restoring Data", lambda p, c: restore_data_backup(entry),
                                          lambda r, e: message("Restore Failed", str(e)) if e else message("Restore Completed", "Data restored."),
                                          cancellable=False))
            return
        def go():
            def done(stage, error):
                if error:
                    message("Restore Failed", str(error))
                    return
                install_with_feedback(sorted(os.path.join(stage, f) for f in os.listdir(stage)), entry["label"], "Restore Backup")
            run_operation("Preparing Restore", lambda p, c: self._extract(entry, p, c), done)
        confirm("Restore APK Backup", "The backed up version is reinstalled through the Android installer. Android refuses "
                "downgrades that would erase data.", go)

    def _extract(self, entry, progress, cancel):
        from splitmanager import extract_bundle
        import tempfile
        stage = tempfile.mkdtemp(prefix="restore-", dir=subdir("workspace"))
        extract_bundle(entry["path"], stage, progress, cancel)
        return stage

    def export(self, entry):
        def done(result, error):
            if error:
                message("Export Failed", str(error))
            else:
                message("Backup Exported", result[0], [("Share", lambda: guarded(lambda: intents.share_files([result[0]])))])
        run_operation("Exporting Backup", lambda p, c: export_backup(entry, p, c), done)


class HistoryScreen(PageScreen):
    title_text = "Operation History"

    def on_enter(self, *_args):
        widgets = [GhostButton(text="Clear History", on_release=lambda *_a: confirm(
            "Clear History", "Delete every history entry?", lambda: (history.clear(), self.on_enter()), "Clear History"))]
        entries = history.all_entries()[:100]
        for item in entries:
            widgets.append(Row(icon="", title=f"{item['operation']}  -  {item['app']}", line1=f"{item['time']}  |  {item['result']}",
                               line2=item.get("error") or item.get("location") or ""))
        if not entries:
            widgets.append(Body(text="No operations yet.", size_hint_y=None, height=dp(40)))
        self.fill(widgets)


class SettingsScreen(PageScreen):
    title_text = "Settings"

    def on_enter(self, *_args):
        mode = Spinner(text=settings.get("export_mode"), values=settings.EXPORT_MODES, size_hint_y=None, height=dp(46),
                       background_normal="", background_color=(0.08, 0.1, 0.2, 1), color=NEON)
        mode.bind(text=lambda _s, v: settings.put("export_mode", v))
        custom = TextInput(text=settings.get("custom_path"), hint_text="Custom Export Path", multiline=False,
                           size_hint_y=None, height=dp(44), background_color=(0.08, 0.1, 0.2, 1),
                           foreground_color=(1, 1, 1, 1), cursor_color=NEON)
        custom.bind(text=lambda _t, v: settings.put("custom_path", v.strip()))
        status = Body(text=f"All Files Access: {'Granted' if core.has_all_files_access() else 'Not Granted'}\n"
                           f"Install Unknown Apps: {'Allowed' if core.can_install_packages() else 'Not Allowed'}\n"
                           "Root Access: tap Check Root Access", size_hint_y=None, height=dp(90))
        about = Body(text="Digibound never bypasses Android security. Conversion, backups of APK files, clones and updates "
                          "work without root. Copying private data between apps needs root. Administrator mode is not used.",
                     size_hint_y=None)
        about.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        about.bind(texture_size=lambda w, s: setattr(w, "height", s[1] + dp(8)))
        self.fill([Heading(text="Export Location"), mode, custom, Heading(text="Permissions"), status,
                   NeonButton(text="Grant All Files Access", on_release=lambda *_a: guarded(intents.open_all_files_settings)),
                   NeonButton(text="Allow Installing Packages", on_release=lambda *_a: guarded(intents.open_install_settings)),
                   NeonButton(text="Check Root Access", on_release=lambda *_a: self.check_root()),
                   GhostButton(text="Clear Icon Cache", on_release=lambda *_a: self.clear_icons()), about])

    def check_root(self):
        run_operation("Checking Root Access", lambda p, c: root.available(),
                      lambda r, e: message("Root Access", "Root access is available." if r else
                                           "Root access is not available. Features that need it stay disabled."),
                      cancellable=False)

    def clear_icons(self):
        folder = subdir("icons")
        for name in os.listdir(folder):
            os.remove(os.path.join(folder, name))
        message("Icon Cache Cleared", "Icons will be created again when needed.")
