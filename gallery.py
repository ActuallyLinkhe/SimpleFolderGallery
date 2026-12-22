"""Entry for Simple Folder Gallery."""
import sys
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
from sfg.dialogs import application_icon
from sfg.window import Window
from sfg.update_dialog import UpdateChecker
from PySide6.QtCore import QTimer


def main():
    app = QApplication(sys.argv)
    app.setApplicationDisplayName("Simple Folder Gallery")
    app.setWindowIcon(application_icon())
    app.setStyle("Fusion")
    palette = QPalette()
    R = QPalette.ColorRole
    for role, color in {
        R.Window: '#242424', R.WindowText: '#dddddd',
        R.Base: '#191919', R.AlternateBase: '#303030',
        R.Text: '#dddddd', R.Button: '#303030', R.ButtonText: '#dddddd',
        R.Highlight: '#454545', R.HighlightedText: '#ffffff',
        R.ToolTipBase: '#303030', R.ToolTipText: '#eeeeee',
        R.Light: '#505050', R.Midlight: '#404040', R.Mid: '#383838',
        R.Dark: '#191919', R.Shadow: '#101010',
        R.Link: '#80b5ed', R.PlaceholderText: '#888888',
    }.items():
        palette.setColor(role, QColor(color))
    for role in (R.WindowText, R.Text, R.ButtonText, R.HighlightedText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor('#777777'))
    app.setPalette(palette)
    window = Window(sys.argv[1] if len(sys.argv) > 1 else None)
    window.show()
    checker = UpdateChecker(window)
    QTimer.singleShot(0, checker.start)
    try:
        exit_code = app.exec()
    finally:
        window.pool.shutdown()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
