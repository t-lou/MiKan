"""Tkinter windows: the project list, one board per project and their dialogs."""

from __future__ import annotations

import contextlib
import tkinter as tk
import tkinter.messagebox as messagebox
import tkinter.ttk as ttk
from collections.abc import Callable
from datetime import date
from pathlib import Path

from mikan import rules, store

NAME = "MiKan"
BUTTON_HEIGHT = 3
BUTTON_WIDTH = 40


def create_window(title: str, parent: tk.Misc) -> tk.Toplevel:
    """A child window, centered over its parent."""
    window = tk.Toplevel(parent)
    window.transient(parent.winfo_toplevel())
    window.title(title)

    def center() -> None:
        if not window.winfo_exists() or not parent.winfo_exists():
            return
        window.update_idletasks()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - window.winfo_width()) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - window.winfo_height()) // 2)
        window.geometry(f"+{x}+{y}")

    window.after_idle(center)
    return window


def button(parent: tk.Misc, text: str, command: Callable[[], object], width: int = BUTTON_WIDTH) -> tk.Button:
    return tk.Button(parent, text=text, command=command, width=width, height=BUTTON_HEIGHT)


def scrollable(window: tk.Misc) -> tuple[tk.Frame, Callable[[], None]]:
    """A frame that scrolls both ways; call the returned function after filling it."""
    holder = tk.Frame(window)
    holder.pack(side=tk.TOP, expand=True, fill=tk.BOTH)
    canvas = tk.Canvas(holder)
    scrollbar = tk.Scrollbar(holder, orient=tk.VERTICAL, command=canvas.yview)
    sideways = tk.Scrollbar(holder, orient=tk.HORIZONTAL, command=canvas.xview)
    frame = tk.Frame(canvas)
    sideways.pack(side=tk.BOTTOM, fill=tk.X)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    canvas.pack(side=tk.LEFT, expand=True, fill=tk.BOTH)
    canvas.create_window(0, 0, anchor=tk.NW, window=frame)
    canvas.configure(yscrollcommand=scrollbar.set, xscrollcommand=sideways.set)

    top = window.winfo_toplevel()
    top.bind("<MouseWheel>", lambda e: canvas.winfo_exists() and canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
    top.bind(
        "<Shift-MouseWheel>", lambda e: canvas.winfo_exists() and canvas.xview_scroll(-1 if e.delta > 0 else 1, "units")
    )
    top.bind("<Button-4>", lambda _: canvas.winfo_exists() and canvas.yview_scroll(-1, "units"))
    top.bind("<Button-5>", lambda _: canvas.winfo_exists() and canvas.yview_scroll(1, "units"))

    def refresh() -> None:
        frame.update_idletasks()
        # As wide as the content, but never wider than the screen.
        canvas.configure(
            scrollregion=canvas.bbox(tk.ALL),
            width=min(max(frame.winfo_reqwidth(), 330), canvas.winfo_screenwidth() - 80),
            height=min(600, canvas.winfo_screenheight() - 250),
        )

    return frame, refresh


def card(parent: tk.Misc, task: rules.Task, command: Callable[[], object]) -> tk.Frame:
    """A task button: background shows priority, the frame around it the deadline."""
    background, border, foreground = rules.card_colors(task, date.today())
    frame = tk.Frame(parent, background=border)
    tile = button(frame, f"{task['title']}\n{task['deadline']}", command)
    tile.configure(background=background, foreground=foreground)
    tile.pack(padx=5, pady=5)
    return frame


class Board:
    """The window of one project."""

    def __init__(self, app: App, project: store.Project) -> None:
        self.app = app
        self.project = project
        self.window = create_window(f"{NAME} {project.name}", app.root)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        for sequence in ("<Control-s>", "<Command-s>"):
            self._bind(sequence, self.save)
        for sequence in ("<Control-n>", "<Command-n>"):
            self._bind(sequence, self.edit_task)
        self.refresh()

    def _bind(self, sequence: str, action: Callable[[], object]) -> None:
        with contextlib.suppress(tk.TclError):  # "Command" only exists on macOS
            self.window.bind(sequence, lambda _: action())

    def refresh(self) -> None:
        for child in self.window.winfo_children():
            if not isinstance(child, tk.Toplevel):  # keep open dialogs
                child.destroy()
        self._update_title()

        actions = {
            "new": self.edit_task,
            "save": self.save,
            "backup": self.backup,
            "delete": self.delete,
            "hidden": self.show_hidden,
            "raw": lambda: self.edit_json(saved=True),
            "tmp": lambda: self.edit_json(saved=False),
        }
        toolbar = tk.Frame(self.window)
        toolbar.pack(side=tk.BOTTOM, fill=tk.X)
        for text, command in actions.items():
            button(toolbar, text, command, width=8).pack(side=tk.LEFT, expand=True, fill=tk.X)

        frame, update_scroll = scrollable(self.window)
        for column, step in enumerate(self.project.steps):
            tk.Label(frame, text=step, width=BUTTON_WIDTH, height=BUTTON_HEIGHT).grid(row=0, column=column)
            for row, (idx, task) in enumerate(self.project.tasks_in(step).items(), start=1):
                card(frame, task, lambda i=idx: self.edit_task(i)).grid(row=row, column=column)
        update_scroll()

    def _update_title(self) -> None:
        marker = " *" if self.project.is_dirty() else ""
        self.window.title(f"{NAME} {self.project.name}{marker}")

    def save(self) -> bool:
        try:
            self.project.save()
        except OSError as error:
            messagebox.showerror(NAME, f"Could not save:\n{error}", parent=self.window)
            return False
        self._update_title()
        return True

    def backup(self) -> None:
        try:
            path = self.project.backup()
        except OSError as error:
            messagebox.showerror(NAME, f"Could not write the backup:\n{error}", parent=self.window)
            return
        messagebox.showinfo(NAME, f"Backup written:\n{path.name}", parent=self.window)

    def delete(self) -> None:
        question = f"Delete project '{self.project.name}'? Backups are kept."
        if messagebox.askyesno(NAME, question, icon=messagebox.WARNING, parent=self.window):
            try:
                self.project.delete()
            except OSError as error:
                messagebox.showerror(NAME, f"Could not delete:\n{error}", parent=self.window)
                return
            self.app.forget(self)
            self.app.show_projects()

    def confirm_close(self) -> bool:
        """Offer to save unsaved changes; False means the user wants to keep the board open."""
        if not self.project.is_dirty():
            return True
        question = f"Save the changes to '{self.project.name}'?"
        answer = messagebox.askyesnocancel(NAME, question, parent=self.window)
        if answer is None:
            return False
        return self.save() if answer else True

    def close(self) -> None:
        if self.confirm_close():
            self.app.forget(self)

    def edit_task(self, idx: int | None = None) -> None:
        task = None if idx is None else self.project.data["tasks"][idx]
        dialog = create_window(f"{NAME} {self.project.name} " + ("new task" if task is None else "task"), self.window)

        title = tk.Text(dialog, height=3, width=BUTTON_WIDTH)
        title.insert(tk.END, "title" if task is None else task["title"])
        title.pack(fill=tk.BOTH, expand=True)
        description = tk.Text(dialog, height=10, width=BUTTON_WIDTH)
        description.insert(tk.END, "description" if task is None else task["text"])
        description.pack(fill=tk.BOTH, expand=True)

        level = ttk.Combobox(dialog, state="readonly", justify="center", values=rules.LEVELS)
        level.set("normal" if task is None else task["level"])
        level.pack(fill=tk.X)
        dates = rules.upcoming_working_days(date.today())
        current = date.today().isoformat() if task is None else task["deadline"]
        if current not in dates:
            dates.insert(0, current)
        deadline = ttk.Combobox(dialog, justify="center", values=dates)
        deadline.set(current)
        deadline.pack(fill=tk.X)

        def store_as(step: str) -> None:
            edited: rules.Task = {
                "step": step,
                "title": title.get("1.0", tk.END).strip(),
                "text": description.get("1.0", tk.END).strip(),
                "level": level.get(),
                "deadline": deadline.get().strip(),
            }
            try:
                self.project.put_task(idx, edited)
            except ValueError as error:
                messagebox.showerror(NAME, str(error), parent=dialog)
                return
            dialog.destroy()
            self.refresh()

        # (label, target step) of the move buttons
        steps = self.project.steps
        if task is None:
            moves = [("add", steps[0])]
        elif task["step"] == rules.HIDDEN:
            moves = [(f"← back to {steps[0]}", steps[0])]
        else:
            here = steps.index(task["step"])
            after = [*steps, rules.HIDDEN][here + 1]
            moves = [("↻ update", task["step"])]
            if here > 0:
                moves.append((f"← {steps[here - 1]}", steps[here - 1]))
            moves.append((f"{after} →", after))
        for text, step in moves:
            button(dialog, text, lambda s=step: store_as(s)).pack(fill=tk.BOTH)
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        title.focus_set()
        title.tag_add(tk.SEL, "1.0", "end-1c")

    def show_hidden(self) -> None:
        window = create_window(f"{NAME} {self.project.name} hidden", self.window)
        frame, update_scroll = scrollable(window)
        for idx, task in self.project.tasks_in(rules.HIDDEN).items():
            card(frame, task, lambda i=idx: [window.destroy(), self.edit_task(i)]).pack(fill=tk.X)
        update_scroll()

    def edit_json(self, saved: bool) -> None:
        """Edit the saved file's or the current JSON; edits apply to memory on close."""
        try:
            text = self.project.saved_text() if saved else self.project.to_json()
        except OSError as error:
            messagebox.showerror(NAME, str(error), parent=self.window)
            return
        window = create_window(f"{NAME} {self.project.name} " + ("saved" if saved else "current"), self.window)
        field = tk.Text(window, height=20, width=120)
        field.insert(tk.END, text)
        field.pack(fill=tk.BOTH, expand=True)
        field.edit_modified(False)

        def close() -> None:
            # Only looking at the saved file must not throw away unsaved changes.
            if field.edit_modified():
                try:
                    self.project.replace(field.get("1.0", tk.END))
                except ValueError as error:
                    keep = messagebox.askyesno(NAME, f"Invalid project data:\n{error}\n\nKeep editing?", parent=window)
                    if keep:
                        return
                else:
                    self.refresh()
            window.destroy()

        window.protocol("WM_DELETE_WINDOW", close)


class App:
    """The project list in the root window, and the open boards."""

    def __init__(self, root: tk.Tk, folder: Path) -> None:
        self.root = root
        self.folder = folder
        self.boards: dict[str, Board] = {}
        root.title(NAME)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.show_projects()

    def show_projects(self) -> None:
        for child in self.root.winfo_children():
            if not isinstance(child, tk.Toplevel):
                child.destroy()
        width = BUTTON_WIDTH * 2
        button(self.root, "create project", self.new_project, width).pack()
        for name in store.list_projects(self.folder):
            button(self.root, name, lambda n=name: self.open(n), width).pack()

    def open(self, name: str) -> None:
        board = self.boards.get(name)
        if board is not None:  # one window per project, so two cannot overwrite each other
            board.window.deiconify()
            board.window.lift()
            return
        try:
            project = store.Project(self.folder / (name + store.EXT))
        except (OSError, ValueError) as error:
            messagebox.showerror(NAME, f"Could not open '{name}':\n{error}", parent=self.root)
            return
        self.boards[name] = Board(self, project)

    def forget(self, board: Board) -> None:
        self.boards.pop(board.project.name, None)
        board.window.destroy()

    def quit(self) -> None:
        if all(board.confirm_close() for board in list(self.boards.values())):
            self.root.destroy()

    def new_project(self) -> None:
        window = create_window(f"{NAME} create", self.root)
        name = tk.Text(window, height=BUTTON_HEIGHT, width=BUTTON_WIDTH * 2)
        name.insert(tk.END, "name_of_the_new_project")
        name.pack()
        steps = tk.Text(window, height=BUTTON_HEIGHT * 5, width=BUTTON_WIDTH * 2)
        steps.insert(tk.END, "\n".join(rules.DEFAULT_STEPS))
        steps.pack()

        def create() -> None:
            try:
                store.create_project(self.folder, name.get("1.0", tk.END), steps.get("1.0", tk.END).split("\n"))
            except (OSError, ValueError) as error:
                messagebox.showerror(NAME, str(error), parent=window)
                return
            window.destroy()
            self.show_projects()

        button(window, "create", create, BUTTON_WIDTH * 2).pack()


def run(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    root = tk.Tk()
    App(root, folder)
    root.mainloop()
