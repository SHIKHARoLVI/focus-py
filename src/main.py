#/usr/bin/env python3
"""
focus.py - List & Calendar viewer with XDG config integration using Qt (PySide6).

Now supports adding tasks and adding calendar events (persisted to config files).

Usage:
    python focus.py             # tries to load config on startup
    python focus.py one two     # starts with provided items
    python focus.py "one;two"   # single quoted string with separators

Requires:
    pip install PySide6
"""
from __future__ import annotations
import json
import os
import re
import sys
from pathlib import Path
from typing import List, Dict, Any

from PySide6.QtCore import Qt, QDate, QTime
from PySide6.QtGui import QTextCharFormat, QColor, QBrush
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QTabWidget,
    QCalendarWidget,
    QDateEdit,
    QTimeEdit,
)


APP_TITLE = "List & Calendar Viewer - focus (Qt/PySide6)"


def get_config_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "focus"
    else:
        home = os.environ.get("HOME") or Path.home()
        return Path(home) / ".config" / "focus"


def get_tasks_path() -> Path:
    return get_config_dir() / "config.json"


def get_calendar_path() -> Path:
    return get_config_dir() / "calendar.json"


def ensure_config_dir_exists() -> None:
    d = get_config_dir()
    d.mkdir(parents=True, exist_ok=True)


def read_tasks_from_config() -> List[str]:
    """
    Read the tasks array from config.json and return list of display strings.
    Raises FileNotFoundError, json.JSONDecodeError, ValueError on missing tasks.
    """
    config_path = get_tasks_path()
    data = config_path.read_text(encoding="utf-8")
    v = json.loads(data)
    tasks = v.get("tasks")
    if not isinstance(tasks, list):
        raise ValueError(f"No top-level 'tasks' array in {config_path!s}")
    out: List[str] = []
    for t in tasks:
        if isinstance(t, str):
            out.append(t)
        else:
            out.append(json.dumps(t, separators=(",", ":")))
    return out


def write_tasks_to_config(items: List[str]) -> None:
    """
    Write the list of tasks (strings) back to config.json as {"tasks": [...] }.
    This will overwrite the previous tasks array. Non-string tasks will be
    written as strings (compact JSON) if they were displayed as such.
    """
    ensure_config_dir_exists()
    config_path = get_tasks_path()
    obj = {"tasks": items}
    config_path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def read_calendar_from_config() -> Dict[str, List[Dict[str, Any]]]:
    """
    Read calendar.json and return a mapping date_str -> list of event dicts.
    Expected calendar.json structure:
    { "events": [ { "date": "YYYY-MM-DD", "title": "...", "time": "HH:MM", "description": "..." }, ... ] }
    """
    calendar_path = get_calendar_path()
    data = calendar_path.read_text(encoding="utf-8")
    v = json.loads(data)
    events = v.get("events")
    if not isinstance(events, list):
        raise ValueError(f"No top-level 'events' array in {calendar_path!s}")
    out: Dict[str, List[Dict[str, Any]]] = {}
    for e in events:
        if isinstance(e, dict):
            date_str = e.get("date")
            if not isinstance(date_str, str):
                continue
            date_key = date_str.strip()
            if date_key:
                out.setdefault(date_key, []).append(e)
        else:
            continue
    return out


def write_calendar_to_config(events_by_date: Dict[str, List[Dict[str, Any]]]) -> None:
    """
    Write events_by_date back to calendar.json in the format {"events": [...]}.
    """
    ensure_config_dir_exists()
    calendar_path = get_calendar_path()
    combined: List[Dict[str, Any]] = []
    for date_str, evs in events_by_date.items():
        for ev in evs:
            # ensure date is set
            ecopy = dict(ev)
            ecopy["date"] = date_str
            combined.append(ecopy)
    calendar_path.write_text(json.dumps({"events": combined}, indent=2, ensure_ascii=False), encoding="utf-8")


def parse_items(s: str) -> List[str]:
    parts = re.split(r"[\n,;]+", s)
    return [p.strip() for p in parts if p.strip()]


class TasksTab(QWidget):
    def __init__(self, initial_items: List[str] | None = None, initial_hint: str | None = None):
        super().__init__()
        layout = QVBoxLayout()
        self.setLayout(layout)

        lbl_input = QLabel("Enter items (one per line, or comma/semicolon separated):")
        layout.addWidget(lbl_input)

        self.input_text = QTextEdit()
        self.input_text.setAcceptRichText(False)
        self.input_text.setPlaceholderText("item1\nitem2\nitem3")
        self.input_text.setFixedHeight(160)
        layout.addWidget(self.input_text)

        btn_layout = QHBoxLayout()
        layout.addLayout(btn_layout)

        self.btn_parse = QPushButton("Parse")
        self.btn_clear = QPushButton("Clear")
        self.btn_add = QPushButton("Add Task")
        self.btn_reload_tasks = QPushButton("Reload tasks")
        btn_layout.addWidget(self.btn_parse)
        btn_layout.addWidget(self.btn_clear)
        btn_layout.addWidget(self.btn_add)
        btn_layout.addWidget(self.btn_reload_tasks)
        btn_layout.addStretch()

        self.count_label = QLabel("Items: 0")
        layout.addWidget(self.count_label)

        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget)

        # Connect
        self.btn_parse.clicked.connect(self.on_parse)
        self.btn_clear.clicked.connect(self.on_clear)
        self.btn_add.clicked.connect(self.on_add_task)
        self.btn_reload_tasks.clicked.connect(self.on_reload_tasks)
        self.list_widget.itemDoubleClicked.connect(self.on_edit_item)

        # init
        if initial_items:
            self.set_items(initial_items)
            self.input_text.setPlainText("\n".join(initial_items))
        elif initial_hint:
            self.input_text.setPlainText(initial_hint)

    def set_items(self, items: List[str]) -> None:
        self.list_widget.clear()
        for it in items:
            self.list_widget.addItem(it)
        self.count_label.setText(f"Items: {self.list_widget.count()}")

    def on_parse(self) -> None:
        txt = self.input_text.toPlainText()
        items = parse_items(txt)
        self.set_items(items)
        # attempt to save parsed items
        try:
            write_tasks_to_config(items)
        except Exception as e:
            QMessageBox.warning(self, "Save error", f"Could not save tasks to config: {e}")

    def on_clear(self) -> None:
        self.input_text.clear()
        self.list_widget.clear()
        self.count_label.setText("Items: 0")
        # save empty tasks
        try:
            write_tasks_to_config([])
        except Exception as e:
            QMessageBox.warning(self, "Save error", f"Could not save tasks to config: {e}")

    def on_reload_tasks(self) -> None:
        try:
            items = read_tasks_from_config()
            self.set_items(items)
            self.input_text.setPlainText("\n".join(items))
        except Exception as e:
            self.input_text.setPlainText(f"Could not load config tasks (will still allow manual input):\n{e}")
            self.set_items([])

    def on_edit_item(self, item) -> None:
        from PySide6.QtWidgets import QInputDialog

        old = item.text()
        new, ok = QInputDialog.getText(self, "Edit item", "Edit item:", text=old)
        if ok:
            item.setText(new)
            # persist changes
            try:
                items = [self.list_widget.item(i).text() for i in range(self.list_widget.count())]
                write_tasks_to_config(items)
            except Exception as e:
                QMessageBox.warning(self, "Save error", f"Could not save tasks to config: {e}")

    def on_add_task(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        text, ok = QInputDialog.getText(self, "Add Task", "Task:")
        if ok and text.strip():
            self.list_widget.addItem(text.strip())
            self.count_label.setText(f"Items: {self.list_widget.count()}")
            # persist
            try:
                items = [self.list_widget.item(i).text() for i in range(self.list_widget.count())]
                write_tasks_to_config(items)
            except Exception as e:
                QMessageBox.warning(self, "Save error", f"Could not save tasks to config: {e}")


class AddEventDialog(QDialog):
    def __init__(self, parent=None, default_date: QDate | None = None):
        super().__init__(parent)
        self.setWindowTitle("Add Event")
        self.setMinimumWidth(420)

        form = QFormLayout(self)

        self.date_edit = QDateEdit(calendarPopup=True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.setDate(default_date or QDate.currentDate())
        form.addRow("Date:", self.date_edit)

        self.time_edit = QTimeEdit()
        self.time_edit.setDisplayFormat("HH:mm")
        self.time_edit.setTime(QTime.currentTime())
        form.addRow("Time (optional):", self.time_edit)

        self.title_edit = QLineEdit()
        form.addRow("Title:", self.title_edit)

        self.desc_edit = QTextEdit()
        self.desc_edit.setFixedHeight(120)
        form.addRow("Description:", self.desc_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def get_event(self) -> Dict[str, Any]:
        date_str = self.date_edit.date().toString("yyyy-MM-dd")
        time_str = self.time_edit.time().toString("HH:mm")
        title = self.title_edit.text().strip()
        desc = self.desc_edit.toPlainText().strip()
        ev: Dict[str, Any] = {"date": date_str}
        if title:
            ev["title"] = title
        if time_str:
            ev["time"] = time_str
        if desc:
            ev["description"] = desc
        return ev


class CalendarTab(QWidget):
    def __init__(self):
        super().__init__()
        self.events_by_date: Dict[str, List[Dict[str, Any]]] = {}
        layout = QVBoxLayout()
        self.setLayout(layout)

        top_layout = QHBoxLayout()
        layout.addLayout(top_layout)

        self.btn_reload_calendar = QPushButton("Reload calendar")
        self.btn_add_event = QPushButton("Add Event")
        top_layout.addWidget(self.btn_reload_calendar)
        top_layout.addWidget(self.btn_add_event)
        top_layout.addStretch()

        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(True)
        layout.addWidget(self.calendar, stretch=3)

        self.events_list = QListWidget()
        layout.addWidget(QLabel("Events for selected date:"))
        layout.addWidget(self.events_list, stretch=2)

        # connections
        self.calendar.selectionChanged.connect(self.on_date_changed)
        self.btn_reload_calendar.clicked.connect(self.load_calendar)
        self.btn_add_event.clicked.connect(self.on_add_event)
        self.events_list.itemDoubleClicked.connect(self.show_event_details)

        # initial load
        try:
            self.load_calendar()
        except Exception as e:
            self.events_list.clear()
            self.events_list.addItem(f"Could not load calendar.json: {e}")

    def clear_date_formats(self):
        for dstr in list(self.events_by_date.keys()):
            qd = QDate.fromString(dstr, "yyyy-MM-dd")
            if qd.isValid():
                self.calendar.setDateTextFormat(qd, QTextCharFormat())

    def mark_event_dates(self):
        fmt = QTextCharFormat()
        fmt.setBackground(QBrush(QColor("#b3d9ff")))
        for dstr in self.events_by_date.keys():
            qd = QDate.fromString(dstr, "yyyy-MM-dd")
            if qd.isValid():
                self.calendar.setDateTextFormat(qd, fmt)

    def load_calendar(self) -> None:
        try:
            self.events_by_date = read_calendar_from_config()
        except Exception as e:
            raise e
        self.clear_date_formats()
        self.mark_event_dates()
        self.on_date_changed()

    def on_date_changed(self) -> None:
        qd = self.calendar.selectedDate()
        dstr = qd.toString("yyyy-MM-dd")
        self.events_list.clear()
        events = self.events_by_date.get(dstr, [])
        if not events:
            self.events_list.addItem("(No events)")
            return
        for ev in events:
            title = ev.get("title") or ev.get("summary") or "<untitled>"
            time = ev.get("time", "")
            display = f"{time} — {title}" if time else title
            self.events_list.addItem(display)

    def show_event_details(self, item) -> None:
        qd = self.calendar.selectedDate()
        dstr = qd.toString("yyyy-MM-dd")
        index = self.events_list.row(item)
        events = self.events_by_date.get(dstr, [])
        if not events or index >= len(events):
            return
        ev = events[index]
        title = ev.get("title", "<untitled>")
        time = ev.get("time", "")
        desc = ev.get("description", "")
        details = f"Date: {dstr}\nTime: {time}\n\nTitle: {title}\n\n{desc}"
        QMessageBox.information(self, "Event details", details)

    def on_add_event(self) -> None:
        default_date = self.calendar.selectedDate()
        dlg = AddEventDialog(self, default_date=default_date)
        if dlg.exec() == QDialog.Accepted:
            ev = dlg.get_event()
            date_key = ev["date"]
            self.events_by_date.setdefault(date_key, []).append(ev)
            # persist to calendar.json
            try:
                write_calendar_to_config(self.events_by_date)
            except Exception as e:
                QMessageBox.warning(self, "Save error", f"Could not save calendar to config: {e}")
            # update UI
            self.clear_date_formats()
            self.mark_event_dates()
            # if added event is for selected date, refresh list
            if date_key == self.calendar.selectedDate().toString("yyyy-MM-dd"):
                self.on_date_changed()


class MainWindow(QMainWindow):
    def __init__(self, initial_items: List[str] | None = None, initial_hint: str | None = None):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(900, 700)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout()
        central.setLayout(main_layout)

        # Tab widget containing Tasks and Calendar
        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs, stretch=1)

        # Tasks tab
        self.tasks_tab = TasksTab(initial_items=initial_items, initial_hint=initial_hint)
        self.tabs.addTab(self.tasks_tab, "Tasks")

        # Calendar tab
        self.calendar_tab = CalendarTab()
        self.tabs.addTab(self.calendar_tab, "Calendar")

        # Status bar
        self.status = QStatusBar()
        self.setStatusBar(self.status)


def main() -> int:
    args = sys.argv[1:]
    initial_items = None
    initial_hint = "Enter items here (one per line, or comma/semicolon separated), then click Parse."

    if args:
        if len(args) == 1:
            initial_items = parse_items(args[0])
            initial_hint = args[0]
        else:
            initial_items = [a for a in args if a.strip()]
    else:
        # try load tasks on startup
        try:
            cfg_items = read_tasks_from_config()
            initial_items = cfg_items
        except Exception as e:
            initial_items = None
            initial_hint = f"Could not load config tasks (will still allow manual input):\n{e}"

    app = QApplication(sys.argv)
    w = MainWindow(initial_items=initial_items, initial_hint=initial_hint)
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
