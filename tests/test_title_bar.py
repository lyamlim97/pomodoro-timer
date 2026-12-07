from PySide6.QtWidgets import QApplication, QDialog, QLabel

from pomodoro.ui import title_bar


def test_colorref_is_0x00bbggrr():
    assert title_bar._colorref("#15171e") == 0x1E1715


def test_every_shown_window_gets_a_dark_title_bar(qtbot, monkeypatch):
    styled = []
    monkeypatch.setattr(title_bar, "apply_dark_title_bar", styled.append)
    title_bars = title_bar.install(QApplication.instance())
    try:
        dialog = QDialog()
        child = QLabel("not a window", dialog)
        qtbot.addWidget(dialog)
        dialog.show()
        assert dialog in styled
        assert child not in styled
    finally:
        QApplication.instance().removeEventFilter(title_bars)


def test_apply_dark_title_bar_on_a_real_window(qtbot):
    dialog = QDialog()
    qtbot.addWidget(dialog)
    title_bar.apply_dark_title_bar(dialog)  # must not raise, on any platform
