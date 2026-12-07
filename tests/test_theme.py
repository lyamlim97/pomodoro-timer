from PySide6.QtCore import QSize

from pomodoro.ui import theme


def test_app_icon_renders(qtbot):
    assert theme.ICON_PATH.exists()
    icon = theme.app_icon()
    assert not icon.isNull()
    # Null here means Qt could not load the SVG (e.g. QtSvg is missing).
    assert not icon.pixmap(24).isNull()


def test_app_icon_pixels_are_crisp(qtbot):
    """No antialiasing: every pixel is fully opaque or fully transparent, at every size."""
    icon = theme.app_icon()
    for size in theme.ICON_SIZES:
        # At ratio 1 so the result doesn't depend on this machine's display scaling.
        image = icon.pixmap(QSize(size, size), 1.0).toImage()
        assert image.width() == size
        alphas = {image.pixelColor(x, y).alpha() for x in range(size) for y in range(size)}
        assert alphas == {0, 255}
