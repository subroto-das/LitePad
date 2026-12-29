import os
import sys
from datetime import datetime

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QIcon,
    QKeySequence,
    QPainter,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStatusBar,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from pygments import lex
from pygments.lexers import TextLexer, get_lexer_for_filename
from pygments.styles import get_style_by_name
from pygments.util import ClassNotFound

APP_NAME = "LitePad"
APP_VERSION = "1.0.8"
DEVELOPER_NAME = "Subroto Das"


def get_asset_path(filename: str) -> str:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, "assets", filename)


class PygmentsHighlighter(QSyntaxHighlighter):
    """Syntax highlighter powered by Pygments."""

    def __init__(self, document, lexer=None, style_name="monokai"):
        super().__init__(document)
        self.lexer = lexer or TextLexer()
        self.style_name = style_name
        self.style = get_style_by_name(style_name)
        self.formats = {}
        self._build_formats()

    def _build_formats(self):
        self.formats.clear()
        for token, style in self.style:
            fmt = QTextCharFormat()
            if style["color"]:
                fmt.setForeground(QColor(f"#{style['color']}"))
            if style["bold"]:
                fmt.setFontWeight(QFont.Bold)
            if style["italic"]:
                fmt.setFontItalic(True)
            self.formats[token] = fmt

    def set_lexer(self, lexer):
        self.lexer = lexer
        self.rehighlight()

    def set_style(self, style_name: str):
        self.style_name = style_name
        self.style = get_style_by_name(style_name)
        self._build_formats()
        self.rehighlight()

    def highlightBlock(self, text: str):
        if isinstance(self.lexer, TextLexer):
            return
        index = 0
        for token, value in lex(text, self.lexer):
            length = len(value)
            token_type = token
            while token_type not in self.formats and token_type.parent:
                token_type = token_type.parent
            if token_type in self.formats:
                self.setFormat(index, length, self.formats[token_type])
            index += length


class LineNumberArea(QWidget):
    """Left-side line number gutter for EditorTab."""

    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self.editor.line_number_area_width(), 0)

    def paintEvent(self, event):
        self.editor.line_number_area_paint_event(event)


class EditorTab(QPlainTextEdit):
    """Custom editor tab with line numbers, current line highlight, and syntax highlighting."""

    def __init__(self, dark_mode: bool = True):
        super().__init__()
        self.file_path = None
        self.is_modified = False
        self.dark_mode = dark_mode
        self.zoom_level = 100
        self.base_font_size = 11

        font = QFont("Consolas", self.base_font_size)
        font.setStyleHint(QFont.Monospace)
        self.setFont(font)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)

        style_name = "monokai" if dark_mode else "default"
        self.highlighter = PygmentsHighlighter(self.document(), style_name=style_name)

        self.line_number_area = LineNumberArea(self)
        self.blockCountChanged.connect(self.update_line_number_area_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.cursorPositionChanged.connect(self.highlight_current_line)

        self.update_line_number_area_width(0)
        self.highlight_current_line()

    def line_number_area_width(self) -> int:
        digits = max(2, len(str(max(1, self.blockCount()))))
        space = 14 + self.fontMetrics().horizontalAdvance("9") * digits
        return space

    def update_line_number_area_width(self, _):
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def update_line_number_area(self, rect: QRect, dy: int):
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            self.line_number_area.update(0, rect.y(), self.line_number_area.width(), rect.height())

        if rect.contains(self.viewport().rect()):
            self.update_line_number_area_width(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.line_number_area.setGeometry(QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height()))

    def line_number_area_paint_event(self, event):
        painter = QPainter(self.line_number_area)
        gutter_bg = QColor("#1e1f1c") if self.dark_mode else QColor("#f4f4f5")
        border_col = QColor("#363732") if self.dark_mode else QColor("#e4e4e7")
        normal_fg = QColor("#75715e") if self.dark_mode else QColor("#71717a")
        active_fg = QColor("#f8f8f2") if self.dark_mode else QColor("#18181b")

        painter.fillRect(event.rect(), gutter_bg)
        painter.setPen(border_col)
        painter.drawLine(
            self.line_number_area.width() - 1,
            event.rect().top(),
            self.line_number_area.width() - 1,
            event.rect().bottom(),
        )

        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = int(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        current_block = self.textCursor().blockNumber()

        gutter_font = QFont(self.font())
        painter.setFont(gutter_font)

        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                number = str(block_number + 1)
                painter.setPen(active_fg if block_number == current_block else normal_fg)
                painter.drawText(
                    0,
                    top,
                    self.line_number_area.width() - 8,
                    self.fontMetrics().height(),
                    Qt.AlignRight | Qt.AlignVCenter,
                    number,
                )

            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            block_number += 1

    def highlight_current_line(self):
        extra_selections = []
        if not self.isReadOnly():
            selection = QTextEdit.ExtraSelection()
            line_color = QColor("#32332d") if self.dark_mode else QColor("#f0f4ff")
            selection.format.setBackground(line_color)
            selection.format.setProperty(QTextFormat.FullWidthSelection, True)
            selection.cursor = self.textCursor()
            selection.cursor.clearSelection()
            extra_selections.append(selection)
        self.setExtraSelections(extra_selections)

    def set_theme_mode(self, dark_mode: bool):
        self.dark_mode = dark_mode
        style_name = "monokai" if dark_mode else "default"
        self.highlighter.set_style(style_name)
        self.highlight_current_line()
        self.line_number_area.update()

    def set_language_by_filename(self, filename: str) -> str:
        try:
            lexer = get_lexer_for_filename(filename)
        except ClassNotFound:
            lexer = TextLexer()
        self.highlighter.set_lexer(lexer)
        return lexer.name

    def update_zoom(self, delta: int):
        new_zoom = max(50, min(400, self.zoom_level + delta))
        if new_zoom != self.zoom_level:
            self.zoom_level = new_zoom
            font = self.font()
            font.setPointSize(max(6, int(self.base_font_size * (self.zoom_level / 100))))
            self.setFont(font)
            self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
            self.update_line_number_area_width(0)

    def reset_zoom(self):
        self.zoom_level = 100
        font = self.font()
        font.setPointSize(self.base_font_size)
        self.setFont(font)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self.update_line_number_area_width(0)

    def go_to_line(self, line_number: int):
        block = self.document().findBlockByLineNumber(max(0, line_number - 1))
        if block.isValid():
            cursor = QTextCursor(block)
            self.setTextCursor(cursor)
            self.centerCursor()


class FindReplaceDialog(QDialog):
    """Find and Replace dialog."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Find & Replace — {APP_NAME}")
        self.setFixedWidth(380)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.find_input = QLineEdit()
        self.replace_input = QLineEdit()
        form.addRow("Find:", self.find_input)
        form.addRow("Replace with:", self.replace_input)
        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        self.btn_find = QPushButton("Find Next")
        self.btn_replace = QPushButton("Replace")
        self.btn_replace_all = QPushButton("Replace All")
        btn_layout.addWidget(self.btn_find)
        btn_layout.addWidget(self.btn_replace)
        btn_layout.addWidget(self.btn_replace_all)
        layout.addLayout(btn_layout)

        self.btn_find.clicked.connect(parent.find_next_action)
        self.btn_replace.clicked.connect(parent.replace_one_action)
        self.btn_replace_all.clicked.connect(parent.replace_all_action)


class AboutDialog(QDialog):
    """About dialog showing LitePad logo, name, version, and developer."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setFixedSize(360, 320)

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(10)

        logo_label = QLabel()
        logo_label.setAlignment(Qt.AlignCenter)
        logo_path = get_asset_path("logo.png")
        if os.path.exists(logo_path):
            pixmap = QIcon(logo_path).pixmap(96, 96)
            logo_label.setPixmap(pixmap)
        layout.addWidget(logo_label)

        title_lbl = QLabel(APP_NAME)
        title_font = QFont()
        title_font.setPointSize(20)
        title_font.setBold(True)
        title_lbl.setFont(title_font)
        title_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_lbl)

        version_lbl = QLabel(f"Version: {APP_VERSION}")
        version_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(version_lbl)

        dev_lbl = QLabel(f"Developer: {DEVELOPER_NAME}")
        dev_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(dev_lbl)

        desc_lbl = QLabel("Modern Notepad-inspired text & code editor\nwith line numbers and syntax highlighting.")
        desc_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(desc_lbl)

        btn_ok = QPushButton("OK")
        btn_ok.setFixedWidth(100)
        btn_ok.clicked.connect(self.accept)
        layout.addWidget(btn_ok, alignment=Qt.AlignCenter)


class LitePad(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1060, 720)

        logo_path = get_asset_path("logo.png")
        if os.path.exists(logo_path):
            self.setWindowIcon(QIcon(logo_path))

        self.dark_mode = True
        self.word_wrap_enabled = False

        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.update_status_bar)
        self.setCentralWidget(self.tabs)

        # Status Bar
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.lbl_pos = QLabel("Ln 1, Col 1")
        self.lbl_lines = QLabel("1 lines")
        self.lbl_chars = QLabel("0 chars")
        self.lbl_zoom = QLabel("100%")
        self.lbl_eol = QLabel("CRLF")
        self.lbl_enc = QLabel("UTF-8")
        self.lbl_lang = QLabel("Plain Text")

        for widget in [
            self.lbl_pos,
            self.lbl_lines,
            self.lbl_chars,
            self.lbl_zoom,
            self.lbl_eol,
            self.lbl_enc,
            self.lbl_lang,
        ]:
            widget.setContentsMargins(8, 0, 8, 0)
            self.status.addPermanentWidget(widget)

        self.find_dialog = FindReplaceDialog(self)
        self._build_menus()
        self._apply_theme()
        self.new_tab()

    def _build_menus(self):
        menubar = self.menuBar()

        # File
        file_menu = menubar.addMenu("&File")
        self._add_action(file_menu, "New Tab", QKeySequence.New, self.new_tab)
        self._add_action(file_menu, "Open...", QKeySequence.Open, self.open_file)
        self._add_action(file_menu, "Save", QKeySequence.Save, self.save_file)
        self._add_action(file_menu, "Save As...", QKeySequence("Ctrl+Shift+S"), self.save_file_as)
        file_menu.addSeparator()
        self._add_action(file_menu, "Close Tab", QKeySequence("Ctrl+W"), lambda: self.close_tab(self.tabs.currentIndex()))
        self._add_action(file_menu, "Exit", QKeySequence("Alt+F4"), self.close)

        # Edit
        edit_menu = menubar.addMenu("&Edit")
        self._add_action(edit_menu, "Undo", QKeySequence.Undo, lambda: self.current_editor() and self.current_editor().undo())
        self._add_action(edit_menu, "Redo", QKeySequence.Redo, lambda: self.current_editor() and self.current_editor().redo())
        edit_menu.addSeparator()
        self._add_action(edit_menu, "Cut", QKeySequence.Cut, lambda: self.current_editor() and self.current_editor().cut())
        self._add_action(edit_menu, "Copy", QKeySequence.Copy, lambda: self.current_editor() and self.current_editor().copy())
        self._add_action(edit_menu, "Paste", QKeySequence.Paste, lambda: self.current_editor() and self.current_editor().paste())
        edit_menu.addSeparator()
        self._add_action(edit_menu, "Find / Replace...", QKeySequence.Find, self.show_find_dialog)
        self._add_action(edit_menu, "Go to Line...", QKeySequence("Ctrl+G"), self.go_to_line_dialog)
        self._add_action(edit_menu, "Select All", QKeySequence.SelectAll, lambda: self.current_editor() and self.current_editor().selectAll())
        self._add_action(edit_menu, "Time/Date", QKeySequence("F5"), self.insert_time_date)

        # View
        view_menu = menubar.addMenu("&View")
        self._add_action(view_menu, "Zoom In", QKeySequence.ZoomIn, lambda: self._change_zoom(10))
        self._add_action(view_menu, "Zoom Out", QKeySequence.ZoomOut, lambda: self._change_zoom(-10))
        self._add_action(view_menu, "Restore Default Zoom", QKeySequence("Ctrl+0"), self._reset_zoom)
        view_menu.addSeparator()

        self.act_wrap = QAction("Word Wrap", self, checkable=True, checked=self.word_wrap_enabled)
        self.act_wrap.triggered.connect(self.toggle_word_wrap)
        view_menu.addAction(self.act_wrap)

        self.act_status = QAction("Status Bar", self, checkable=True, checked=True)
        self.act_status.triggered.connect(lambda checked: self.status.setVisible(checked))
        view_menu.addAction(self.act_status)

        view_menu.addSeparator()
        self.act_theme = QAction("Dark Mode", self, checkable=True, checked=self.dark_mode)
        self.act_theme.triggered.connect(self.toggle_theme)
        view_menu.addAction(self.act_theme)

        # Help / About
        help_menu = menubar.addMenu("&Help")
        self._add_action(help_menu, f"About {APP_NAME}", None, self.show_about_dialog)

    def _add_action(self, menu, text, shortcut, slot):
        act = QAction(text, self)
        if shortcut:
            act.setShortcut(shortcut)
        act.triggered.connect(slot)
        menu.addAction(act)
        return act

    def current_editor(self):
        widget = self.tabs.currentWidget()
        return widget if isinstance(widget, EditorTab) else None

    def new_tab(self, title="Untitled", content="", file_path=None):
        editor = EditorTab(dark_mode=self.dark_mode)
        editor.setLineWrapMode(QPlainTextEdit.WidgetWidth if self.word_wrap_enabled else QPlainTextEdit.NoWrap)
        if content:
            editor.setPlainText(content)
        editor.file_path = file_path
        editor.is_modified = False

        if file_path:
            lang_name = editor.set_language_by_filename(file_path)
            editor.setProperty("lang_name", lang_name)
        else:
            editor.setProperty("lang_name", "Plain Text")

        editor.cursorPositionChanged.connect(self.update_status_bar)
        editor.textChanged.connect(lambda ed=editor: self._on_editor_changed(ed))

        idx = self.tabs.addTab(editor, title)
        self.tabs.setCurrentIndex(idx)
        self.update_status_bar()
        return editor

    def _on_editor_changed(self, editor: EditorTab):
        editor.is_modified = True
        idx = self.tabs.indexOf(editor)
        if idx != -1:
            name = os.path.basename(editor.file_path) if editor.file_path else "Untitled"
            self.tabs.setTabText(idx, f"● {name}")
        self.update_status_bar()

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open File",
            "",
            "All Files (*);;Text Files (*.txt);;Python (*.py);;Web (*.html *.css *.js);;JSON (*.json)",
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not open file:\n{e}")
            return
        self.new_tab(title=os.path.basename(path), content=content, file_path=path)

    def save_file(self) -> bool:
        editor = self.current_editor()
        if not editor:
            return False
        if not editor.file_path:
            return self.save_file_as()
        return self._write_to_disk(editor, editor.file_path)

    def save_file_as(self) -> bool:
        editor = self.current_editor()
        if not editor:
            return False
        path, _ = QFileDialog.getSaveFileName(
            self, "Save As", editor.file_path or "Untitled.txt", "Text Files (*.txt);;All Files (*)"
        )
        if not path:
            return False
        if self._write_to_disk(editor, path):
            lang_name = editor.set_language_by_filename(path)
            editor.setProperty("lang_name", lang_name)
            self.update_status_bar()
            return True
        return False

    def _write_to_disk(self, editor: EditorTab, path: str) -> bool:
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(editor.toPlainText())
            editor.file_path = path
            editor.is_modified = False
            idx = self.tabs.indexOf(editor)
            if idx != -1:
                self.tabs.setTabText(idx, os.path.basename(path))
            self.update_status_bar()
            return True
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not save file:\n{e}")
            return False

    def close_tab(self, index: int):
        editor = self.tabs.widget(index)
        if isinstance(editor, EditorTab) and editor.is_modified:
            name = os.path.basename(editor.file_path) if editor.file_path else "Untitled"
            ans = QMessageBox.question(
                self,
                APP_NAME,
                f"Do you want to save changes to {name}?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            )
            if ans == QMessageBox.Save:
                self.tabs.setCurrentIndex(index)
                if not self.save_file():
                    return
            elif ans == QMessageBox.Cancel:
                return

        self.tabs.removeTab(index)
        if self.tabs.count() == 0:
            self.new_tab()

    def closeEvent(self, event):
        for i in range(self.tabs.count()):
            editor = self.tabs.widget(i)
            if isinstance(editor, EditorTab) and editor.is_modified:
                self.tabs.setCurrentIndex(i)
                name = os.path.basename(editor.file_path) if editor.file_path else "Untitled"
                ans = QMessageBox.question(
                    self,
                    APP_NAME,
                    f"Do you want to save changes to {name}?",
                    QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                )
                if ans == QMessageBox.Save:
                    if not self.save_file():
                        event.ignore()
                        return
                elif ans == QMessageBox.Cancel:
                    event.ignore()
                    return
        event.accept()

    def insert_time_date(self):
        editor = self.current_editor()
        if editor:
            editor.insertPlainText(datetime.now().strftime("%I:%M %p %m/%d/%Y"))

    def go_to_line_dialog(self):
        editor = self.current_editor()
        if not editor:
            return
        max_line = max(1, editor.blockCount())
        line_num, ok = QInputDialog.getInt(self, "Go to Line", f"Line number (1 - {max_line}):", 1, 1, max_line, 1)
        if ok:
            editor.go_to_line(line_num)

    def show_find_dialog(self):
        self.find_dialog.show()
        self.find_dialog.raise_()
        self.find_dialog.activateWindow()

    def find_next_action(self):
        editor = self.current_editor()
        query = self.find_dialog.find_input.text()
        if not editor or not query:
            return
        if not editor.find(query):
            cursor = editor.textCursor()
            cursor.movePosition(QTextCursor.Start)
            editor.setTextCursor(cursor)
            editor.find(query)

    def replace_one_action(self):
        editor = self.current_editor()
        query = self.find_dialog.find_input.text()
        replacement = self.find_dialog.replace_input.text()
        if not editor or not query:
            return
        cursor = editor.textCursor()
        if cursor.hasSelection() and cursor.selectedText() == query:
            cursor.insertText(replacement)
        self.find_next_action()

    def replace_all_action(self):
        editor = self.current_editor()
        query = self.find_dialog.find_input.text()
        replacement = self.find_dialog.replace_input.text()
        if not editor or not query:
            return
        editor.setPlainText(editor.toPlainText().replace(query, replacement))

    def _change_zoom(self, delta: int):
        editor = self.current_editor()
        if editor:
            editor.update_zoom(delta)
            self.update_status_bar()

    def _reset_zoom(self):
        editor = self.current_editor()
        if editor:
            editor.reset_zoom()
            self.update_status_bar()

    def toggle_word_wrap(self, checked: bool):
        self.word_wrap_enabled = checked
        mode = QPlainTextEdit.WidgetWidth if checked else QPlainTextEdit.NoWrap
        for i in range(self.tabs.count()):
            editor = self.tabs.widget(i)
            if isinstance(editor, EditorTab):
                editor.setLineWrapMode(mode)

    def toggle_theme(self, checked: bool):
        self.dark_mode = checked
        self._apply_theme()
        for i in range(self.tabs.count()):
            editor = self.tabs.widget(i)
            if isinstance(editor, EditorTab):
                editor.set_theme_mode(self.dark_mode)

    def _apply_theme(self):
        if self.dark_mode:
            self.setStyleSheet("""
                QMainWindow, QWidget { background-color: #1e1e1e; color: #e4e4e7; }
                QPlainTextEdit { background-color: #272822; color: #f8f8f2; border: none; padding: 6px; }
                QMenuBar { background-color: #1e1e1e; color: #e4e4e7; }
                QMenuBar::item:selected { background-color: #333333; }
                QMenu { background-color: #252526; color: #e4e4e7; border: 1px solid #3c3c3c; }
                QMenu::item:selected { background-color: #094771; }
                QTabBar::tab { background-color: #2d2d2d; color: #a1a1aa; padding: 7px 14px; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }
                QTabBar::tab:selected { background-color: #272822; color: #ffffff; }
                QStatusBar { background-color: #1e1e1e; color: #d4d4d8; border-top: 1px solid #333333; }
                QPushButton { background-color: #333338; color: #f4f4f5; border: 1px solid #52525b; padding: 5px 12px; border-radius: 4px; }
                QPushButton:hover { background-color: #3f3f46; }
                QLineEdit { background-color: #27272a; color: #f4f4f5; border: 1px solid #52525b; padding: 4px 6px; border-radius: 4px; }
            """)
        else:
            self.setStyleSheet("""
                QMainWindow, QWidget { background-color: #f4f4f5; color: #18181b; }
                QPlainTextEdit { background-color: #ffffff; color: #18181b; border: none; padding: 6px; }
                QTabBar::tab { background-color: #e4e4e7; color: #52525b; padding: 7px 14px; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }
                QTabBar::tab:selected { background-color: #ffffff; color: #000000; }
                QStatusBar { background-color: #f4f4f5; color: #3f3f46; border-top: 1px solid #d4d4d8; }
                QPushButton { background-color: #ffffff; color: #18181b; border: 1px solid #cbd5e1; padding: 5px 12px; border-radius: 4px; }
                QPushButton:hover { background-color: #f1f5f9; }
                QLineEdit { background-color: #ffffff; color: #18181b; border: 1px solid #cbd5e1; padding: 4px 6px; border-radius: 4px; }
            """)

    def show_about_dialog(self):
        dlg = AboutDialog(self)
        dlg.exec()

    def update_status_bar(self):
        editor = self.current_editor()
        if not editor:
            return
        cursor = editor.textCursor()
        line_num = cursor.blockNumber() + 1
        col_num = cursor.columnNumber() + 1
        total_lines = editor.blockCount()
        chars = len(editor.toPlainText())
        lang = editor.property("lang_name") or "Plain Text"

        self.lbl_pos.setText(f"Ln {line_num}, Col {col_num}")
        self.lbl_lines.setText(f"{total_lines} lines")
        self.lbl_chars.setText(f"{chars} chars")
        self.lbl_zoom.setText(f"{editor.zoom_level}%")
        self.lbl_lang.setText(lang)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    window = LitePad()
    window.show()
    sys.exit(app.exec())
