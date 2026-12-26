"""Review and confirm Lunar CLI operations in a terminal."""

from __future__ import annotations

import curses
from dataclasses import dataclass
import locale
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import textwrap


ROOT = Path(__file__).resolve().parents[1]
PRESETS = ("full", "minimal", "shell", "custom")
MINIMAL = {"hypr", "quickshell", "kitty", "fish", "wofi", "dunst"}
DESCRIPTIONS = {
    "btop": ("System monitor", "Системный монитор"),
    "dunst": ("Notifications", "Уведомления"),
    "fastfetch": ("System information", "Сведения о системе"),
    "fish": ("Fish shell and prompt", "Оболочка Fish и приглашение"),
    "hypr": ("Hyprland, shortcuts and startup", "Hyprland, клавиши и автозапуск"),
    "kitty": ("Terminal", "Терминал"),
    "quickshell": ("Panel and Lunar Settings", "Панель и настройки Lunar"),
    "wofi": ("Application launcher", "Меню приложений"),
    "vpn": ("User tools only; service setup is separate", "Только утилиты, служба ставится отдельно"),
}
LABELS = {
    "select": ("Components", "Компоненты"),
    "plan": ("Review changes", "План изменений"),
    "confirm": ("Confirmation", "Подтверждение"),
    "install": ("Install / relink", "Установить / обновить ссылки"),
    "unlink": ("Unlink selected", "Снять ссылки"),
    "presets": ("Presets", "Наборы"),
    "full": ("Full desktop (without VPN)", "Рабочий стол (без VPN)"),
    "minimal": ("Minimal desktop", "Минимальный набор"),
    "shell": ("Shell only", "Только оболочка"),
    "custom": ("Custom selection", "Свой набор"),
    "selected": ("Selected", "Выбрано"),
    "empty": ("Select at least one component.", "Выберите хотя бы один компонент."),
    "select_keys": ("Up/Down: move   Space: select   Enter: review   M: action   Q: exit",
                    "Вверх/вниз: выбор   Пробел: отметить   Enter: план   M: действие   Q: выход"),
    "plan_keys": ("Up/Down: scroll   Enter: continue   Esc: back", "Вверх/вниз: прокрутка   Enter: далее   Esc: назад"),
    "confirm_keys": ("Tab: switch   Enter: confirm   Esc: back", "Tab: выбор   Enter: подтвердить   Esc: назад"),
    "question": ("Apply these changes?", "Применить изменения?"),
    "yes": ("Yes", "Да"),
    "no": ("No", "Нет"),
    "checking": ("Checking dependencies and paths…", "Проверяю зависимости и пути…"),
    "changed": ("Plan changed. Review it again.", "План изменился. Проверьте его ещё раз."),
    "failed": ("Check failed. Esc: back", "Ошибка проверки. Esc: назад"),
    "small": ("Resize to 48x17 or larger. Q: exit", "Увеличьте окно до 48x17. Q: выход"),
    "running": ("Running", "Выполняется"),
    "done": ("Completed", "Готово"),
    "error": ("Installer failed. Exit status", "Ошибка установки. Код выхода"),
}


def load_packages(root: Path) -> list[str]:
    """Keep the CLI manifest order and reject names that could become options."""
    names = []
    for line in (root / ".packages").read_text().splitlines():
        fields = line.split()
        if not fields or fields[0].startswith("#"):
            continue
        if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", fields[0]):
            raise ValueError("Invalid package name in .packages")
        if fields[0] not in names:
            names.append(fields[0])
    if not names:
        raise ValueError("Empty .packages manifest")
    return names


@dataclass(frozen=True)
class Plan:
    command: list[str]
    output: str
    status: int


def preview(packages: list[str], unlink: bool) -> Plan:
    """Use exactly the same CLI arguments for the dry run and execution."""
    if not packages:
        raise ValueError("No packages selected")
    command = [str(ROOT / "install.sh"), "--cli"]
    if unlink:
        command.append("--uninstall")
    command.extend(packages)
    result = subprocess.run(
        [*command, "--dry-run"], cwd=ROOT, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
    )
    return Plan(command, result.stdout, result.returncode)


class Wizard:
    """Collect a selection and return a reviewed command after confirmation."""

    def __init__(self, packages: list[str]) -> None:
        self.packages = packages
        lang = next((os.environ[k] for k in ("LC_ALL", "LC_MESSAGES", "LANG") if os.getenv(k)), "en")
        self.ru = lang.lower().startswith("ru")
        self.unlink = False
        self.selected = set(packages) - {"vpn"}
        self.preset = "full"
        self.step = "select"
        self.focus = 0
        self.scroll = 0
        self.notice = ""
        self.plan: Plan | None = None
        self.yes = False

    def label(self, key: str) -> str:
        return LABELS[key][self.ru]

    def choose(self) -> None:
        """Select a preset or toggle the focused component."""
        if self.focus < len(PRESETS):
            self.preset = PRESETS[self.focus]
            if self.preset == "full":
                self.selected = set(self.packages) - {"vpn"}
            elif self.preset == "minimal":
                self.selected = MINIMAL.intersection(self.packages)
            elif self.preset == "shell":
                self.selected = {"quickshell"}.intersection(self.packages)
            self.focus = len(PRESETS)
        else:
            self.selected.symmetric_difference_update([self.packages[self.focus - len(PRESETS)]])
            self.preset = "custom"

    def rows(self) -> list[tuple[str, int]]:
        """Render the current step, leaving scrolling to the terminal view."""
        if self.step == "select":
            rows = [(self.label("presets"), curses.A_BOLD)]
            for name in PRESETS:
                marker = "(*)" if name == self.preset else "( )"
                rows.append((f"  {marker}  {self.label(name)}", 0))
            rows.extend([("", 0), (f"{self.label('selected')}  {len(self.selected)}/{len(self.packages)}", curses.A_BOLD)])
            for name in self.packages:
                marker = "[x]" if name in self.selected else "[ ]"
                description = DESCRIPTIONS.get(name, ("", ""))[self.ru]
                rows.append((f"  {marker}  {name:14} {description}", 0))
            self.cursor = self.focus + (1 if self.focus < len(PRESETS) else 3)
            text, _ = rows[self.cursor]
            rows[self.cursor] = (text, curses.A_REVERSE)
            return rows

        assert self.plan is not None
        if self.step == "plan":
            return [(line, 0) for line in self.plan.output.splitlines()]

        names = ", ".join(name for name in self.packages if name in self.selected)
        return [
            (self.label("selected"), curses.A_BOLD), (names, 0), ("", 0),
            (self.label("question"), curses.A_BOLD), ("", 0),
            (f"  {'(*)' if not self.yes else '( )'}  {self.label('no')}", 0 if self.yes else curses.A_REVERSE),
            (f"  {'(*)' if self.yes else '( )'}  {self.label('yes')}", curses.A_REVERSE if self.yes else 0),
        ]

    def draw(self, screen: curses.window) -> bool:
        """Render a compact, scrollable screen. Block hidden actions on resize."""
        height, width = screen.getmaxyx()
        screen.erase()
        if height < 17 or width < 48:
            screen.addnstr(0, 0, self.label("small"), max(0, width - 1))
            return False
        width = min(width - 4, 88)
        x = (screen.getmaxyx()[1] - width) // 2
        top = max(0, (height - 29) // 2)
        bottom = min(height - 1, top + 28)
        heading = f"L U N A R   /   {self.label(self.step)}"
        screen.addstr(top, x, heading, curses.A_BOLD)
        screen.addstr(top, x + width - 7, "[L] " + ("RU" if self.ru else "EN"))
        screen.hline(top + 1, x, curses.ACS_HLINE, width)
        action = self.label("unlink" if self.unlink else "install")
        screen.addstr(top + 2, x, f"[M]  {action}" if self.step == "select" else action, curses.A_BOLD)
        hints = textwrap.wrap(self.label(self.step + "_keys"), width)
        start = top + 4
        visible = bottom - len(hints) - start - 1
        rows = self.rows()
        if self.step == "select":
            self.scroll = max(self.cursor - visible + 1, min(self.cursor, self.scroll))
        else:
            rows = [(part, attr) for text, attr in rows for part in (textwrap.wrap(text, width) or [""])]
        self.scroll = max(0, min(self.scroll, len(rows) - visible))
        if self.step == "confirm" and len(rows) > visible:
            screen.addstr(start, x, self.label("small"))
            return False
        for i, (text, attr) in enumerate(rows[self.scroll:self.scroll + visible]):
            screen.addstr(start + i, x, text[:width].ljust(width), attr)
        if len(rows) > visible:
            counter = f"{self.scroll + 1}-{self.scroll + visible}/{len(rows)}"
            screen.addstr(top + 2, x + width - len(counter), counter)
        screen.hline(bottom - len(hints) - 1, x, curses.ACS_HLINE, width)
        if self.notice:
            screen.addnstr(bottom - len(hints) - 1, x, self.label(self.notice), width, curses.A_BOLD)
        for i, hint in enumerate(hints):
            screen.addstr(bottom - len(hints) + i, x, hint)
        return True

    def review(self, screen: curses.window) -> Plan | None:
        """Recheck the displayed plan immediately before leaving curses."""
        if not self.selected:
            self.notice = "empty"
            return None
        self.notice = "checking"
        self.draw(screen)
        screen.refresh()
        new = preview([p for p in self.packages if p in self.selected], self.unlink)
        if self.step == "confirm" and new == self.plan and not new.status:
            return new
        self.notice = "failed" if new.status else "changed" if self.step == "confirm" else ""
        self.plan = new
        self.step = "plan"
        self.scroll = 0
        return None

    def run(self, screen: curses.window) -> Plan | None:
        """Only a successful plan and a deliberate Yes can start the CLI."""
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        curses.set_escdelay(80)
        while True:
            ready = self.draw(screen)
            key = screen.get_wch()
            if isinstance(key, str):
                key = key.lower()
            if key == "q" or (key == "\x1b" and (not ready or self.step == "select")):
                return None
            if key == "l":
                self.ru = not self.ru
            # Some terminals deliver input before curses receives KEY_RESIZE.
            # Discard that key rather than confirming a now-hidden action.
            cols, lines = os.get_terminal_size()
            if cols and lines and screen.getmaxyx() != (lines, cols):
                curses.resizeterm(lines, cols)
                continue
            if not ready or key in ("l", curses.KEY_RESIZE):
                continue
            enter = key in ("\n", "\r", curses.KEY_ENTER)
            up = key in (curses.KEY_UP, "k")
            down = key in (curses.KEY_DOWN, "j")
            if self.step == "select":
                self.notice = ""
                if key == "m":
                    self.unlink = not self.unlink
                elif up or down:
                    last = len(PRESETS) + len(self.packages) - 1
                    self.focus = min(last, max(0, self.focus + (1 if down else -1)))
                elif key == " " or (enter and self.focus < len(PRESETS)):
                    self.choose()
                elif enter:
                    self.review(screen)
            elif self.step == "plan":
                if key == "\x1b":
                    self.step, self.scroll, self.notice = "select", 0, ""
                elif enter and self.plan and not self.plan.status:
                    self.step, self.scroll, self.notice = "confirm", 0, ""
                    self.yes = False
                elif up or down:
                    self.scroll += 1 if down else -1
                elif key in (curses.KEY_NPAGE, curses.KEY_PPAGE):
                    self.scroll += (1 if key == curses.KEY_NPAGE else -1) * min(18, screen.getmaxyx()[0] - 10)
            elif key in ("\t", " ", curses.KEY_LEFT, curses.KEY_RIGHT):
                self.yes = not self.yes
            elif key == "\x1b" or (enter and not self.yes):
                self.step = "plan"
            elif enter and self.yes:
                confirmed = self.review(screen)
                if confirmed:
                    return confirmed


def main() -> int:
    """Restore the normal terminal before sudo, pacman and the final log."""
    try:
        if not sys.stdin.isatty() or not sys.stdout.isatty() or os.getenv("TERM", "dumb") == "dumb":
            raise ValueError("Use an interactive terminal or run ./install.sh --cli.")
        if locale.nl_langinfo(locale.CODESET).lower() != "utf-8":
            locale.setlocale(locale.LC_CTYPE, "C.UTF-8")
        wizard = Wizard(load_packages(ROOT))
        plan = curses.wrapper(wizard.run)
        if plan is None:
            return 0
        print(f"[lunar] {wizard.label('running')}: {shlex.join(plan.command)}", flush=True)
        status = subprocess.run(plan.command, cwd=ROOT).returncode
        if status:
            print(f"[lunar] {wizard.label('error')}: {status}", file=sys.stderr)
            return status
        print(f"[lunar] {wizard.label('done')}: {wizard.label('unlink' if wizard.unlink else 'install')}")
        return 0
    except (OSError, ValueError, locale.Error, curses.error) as error:
        print(f"[lunar] {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
