import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from pomodoro.controller import AppController
from pomodoro.services.google_sync import GoogleSync
from pomodoro.services.google_tasks_client import TOKEN_FILE, GoogleTasksClient
from pomodoro.services.settings_service import SettingsService
from pomodoro.services.sound_service import SoundService
from pomodoro.services.timer_manager import TimerManager
from pomodoro.ui import theme, title_bar
from pomodoro.ui.main_window import MainWindow

FIRST_LAUNCH_SIZE = (400, 560)


def run() -> int:
    if sys.platform == "win32":
        # Its own taskbar entry and icon, instead of being grouped under python.exe.
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("pomodoro.timer")
    app = QApplication(sys.argv)
    app.setApplicationName("Pomodoro")
    app.setWindowIcon(theme.app_icon())
    title_bar.install(app)
    app.setStyleSheet(theme.STYLESHEET)

    settings_service = SettingsService()
    loaded = settings_service.load()
    manager = TimerManager(loaded.timers)
    google = GoogleSync(
        GoogleTasksClient(Path(settings_service.file_path).parent / TOKEN_FILE),
        loaded.google.sync_interval_min,
        loaded.google.show_completed,
    )
    window = MainWindow(manager, loaded.selected_id, loaded.show_done)
    controller = AppController(loaded, settings_service, manager, google, SoundService(), window)

    if not window.restore_saved_geometry(loaded.window_geometry):
        window.resize(*FIRST_LAUNCH_SIZE)
    app.aboutToQuit.connect(controller.save)  # keep where the window was moved or resized to
    window.show()
    google.refresh()
    return app.exec()
