#!/usr/bin/env python3
"""Terminal version of Cinnamon's System Monitor (Textual + psutil)."""
import os
import signal
import time
from collections import deque

import psutil
from rich.text import Text
from textual.app import App
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.theme import Theme
from textual.widgets import Button, DataTable, Footer, Input, Label, Static, TabbedContent, TabPane

NCPU = psutil.cpu_count() or 1
DOTS = ((1, 8), (2, 16), (4, 32), (64, 128))  # braille dot bits
COLORS = ["#e6194b", "#f58231", "#ffe119", "#bfef45", "#3cb44b", "#42d4f4", "#4363d8", "#b45ee0"]
# key, title, width, biggest first on first click
COLUMNS = [("name", "Process Name", 28, False), ("user", "User", 10, False), ("cpu", "% CPU", 7, True),
           ("pid", "ID", 7, False), ("mem", "Memory", 10, True), ("rtotal", "Disk read total", 17, True),
           ("wtotal", "Disk write total", 18, True), ("rrate", "Disk read", 13, True),
           ("wrate", "Disk write", 13, True), ("nice", "Priority", 10, False)]


def size(n, base=1000):
    units = ("kB", "MB", "GB", "TB", "PB") if base == 1000 else ("KiB", "MiB", "GiB", "TiB", "PiB")
    if n < base:
        return f"{n:.0f} bytes"
    for unit in units:
        n /= base
        if n < base or unit == units[-1]:
            return f"{n:.1f} {unit}"


def priority(n):
    return "Very High" if n < -7 else "High" if n < -2 else "Normal" if n < 3 else "Low" if n < 7 else "Very Low"


class Graph(Static):
    """60 seconds of history drawn with braille dots. top=None means auto-scaled bytes/s."""

    def __init__(self, colors, top=None):
        super().__init__()
        self.history = [deque([None] * 61, 61) for _ in colors]
        self.line_colors, self.ceiling = colors, top

    def push(self, values):
        for series, value in zip(self.history, values):
            series.append(value)
        self.refresh()

    def render(self):
        w, h = self.size.width - 13, self.size.height - 1
        if w < 8 or h < 3:
            return Text()
        top = self.ceiling or 1.1 * max([1024] + [v for s in self.history for v in s if v is not None])
        cells = [[[0, ""] for _ in range(w)] for _ in range(h)]
        for values, color in zip(self.history, self.line_colors):
            previous = None
            for x in range(w * 2):
                i = x * 60 / (w * 2 - 1)
                low = int(i)
                a, b = values[low], values[min(low + 1, 60)]
                if b is None:
                    continue
                a = b if a is None else a
                y = round((1 - min((a + (b - a) * (i - low)) / top, 1)) * (h * 4 - 1))
                last = y if previous is None else previous
                for dot in range(min(y, last), max(y, last) + 1):
                    cell = cells[dot // 4][x // 2]
                    cell[0] |= DOTS[dot % 4][x % 2]
                    cell[1] = color
                previous = y
        out = Text(no_wrap=True)
        marks = {0: 1, h // 2: 0.5, h - 1: 0}
        for row, line in enumerate(cells):
            for bits, color in line:
                out.append(chr(0x2800 + bits) if bits else "·" if row in marks else " ", color or "grey37")
            if row in marks:
                value = top * marks[row]
                out.append(f" {value:.0f} %" if self.ceiling else f" {size(value, 1024)}/s")
            out.append("\n")
        out.append("1 min" + "30 secs".center(w - 10))
        return out


class Confirm(ModalScreen):
    BINDINGS = [("escape", "dismiss(False)", "Cancel")]

    def __init__(self, message):
        super().__init__()
        self.message = message

    def compose(self):
        with Vertical():
            yield Label(self.message, markup=False)
            yield Label("Ending a process can destroy data or break your session.")
            with Horizontal():
                yield Button("Cancel", id="no")
                yield Button("Yes", id="yes", variant="error")

    def on_button_pressed(self, event):
        self.dismiss(event.button.id == "yes")


class SystemMonitor(App):
    TITLE = "System Monitor"
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    TabbedContent, ContentSwitcher, TabPane { height: 1fr; }
    TabPane { padding: 0; }
    #resources { overflow-y: auto; }
    DataTable { height: 1fr; }
    #search { display: none; }
    Graph { height: 1fr; min-height: 5; }
    .title { text-style: bold; padding: 0 1; }
    Confirm { align: center middle; }
    Confirm > Vertical { width: 70; height: auto; padding: 1 2; background: $surface; border: round $primary; }
    Confirm Label { width: 100%; margin-bottom: 1; }
    Confirm Horizontal { height: auto; align-horizontal: right; }
    Confirm Button { margin-left: 2; }
    """
    BINDINGS = [
        ("ctrl+f", "search", "Search"),
        ("a", "all", "My/All"),
        ("ctrl+e,delete", "signal('SIGTERM')", "End"),
        ("ctrl+k", "signal('SIGKILL')", "Kill"),
        ("ctrl+s", "signal('SIGSTOP')", "Stop"),
        Binding("ctrl+c", "signal('SIGCONT')", "Continue", priority=True),
        Binding("escape", "close_search", "Close search", show=False),
        ("q", "quit", "Quit"),
    ]

    show_all, search_term, sort_key, reverse = False, "", "name", False
    rows, disk_io, last_scan, last_net = [], {}, 0, None

    def compose(self):
        with TabbedContent():
            with TabPane("Processes", id="processes"):
                yield Input(placeholder="Search by name, user or ID", id="search")
                yield DataTable(id="procs", cursor_type="row", zebra_stripes=True)
                yield Button("End Process", id="end")
            with TabPane("Resources", id="resources"):
                yield Label("CPU History", classes="title")
                yield Graph([COLORS[i % len(COLORS)] for i in range(NCPU)], top=100)
                yield Static(id="cpu")
                yield Label("Memory and Swap History", classes="title")
                yield Graph(["#ab1852", "#49a835"], top=100)
                yield Static(id="mem")
                yield Label("Network History", classes="title")
                yield Graph(["#2d7db3", "#ee1d00"])
                yield Static(id="net")
            with TabPane("File Systems", id="filesystems"):
                yield DataTable(id="fs", cursor_type="row", zebra_stripes=True)
        yield Footer()

    def on_mount(self):
        self.register_theme(Theme(name="mint", primary="#35a854", accent="#35a854", dark=True))
        self.theme = "mint"
        self.tabbed = self.query_one(TabbedContent)
        self.search = self.query_one("#search", Input)
        self.table = self.query_one("#procs", DataTable)
        self.fs = self.query_one("#fs", DataTable)
        self.cpu_graph, self.mem_graph, self.net_graph = self.query(Graph)
        self.legends = [self.query_one(f"#{name}", Static) for name in ("cpu", "mem", "net")]
        self.fs.add_columns("Device", "Directory", "Type", "Total", "Available", "Used")
        psutil.cpu_percent(percpu=True)
        self.scan()
        self.sample()
        self.disks()
        self.set_timer(1, self.scan)  # early second reading so % CPU is not all zero
        self.set_interval(3, self.scan)
        self.set_interval(1, self.sample)
        self.set_interval(5, self.disks)
        self.table.focus()

    def scan(self):
        now = time.monotonic()
        elapsed, self.last_scan = now - self.last_scan, now
        rows, disk_io = [], {}
        for p in psutil.process_iter():
            try:
                with p.oneshot():
                    cpu = p.cpu_percent() / NCPU
                    try:
                        io = p.io_counters()
                        read, write = io.read_bytes, io.write_bytes
                    except psutil.AccessDenied:
                        read = write = 0
                    old = self.disk_io.get(p, (read, write))
                    disk_io[p] = (read, write)
                    if not self.show_all and p.uids().effective != os.getuid():
                        continue
                    memory = p.memory_info()
                    rows.append(dict(
                        proc=p, pid=p.pid, name=p.name(), user=p.username(), cpu=cpu,
                        mem=memory.rss - memory.shared, rtotal=read, wtotal=write,
                        rrate=max(read - old[0], 0) / elapsed, wrate=max(write - old[1], 0) / elapsed,
                        nice=p.nice()))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        self.rows, self.disk_io = rows, disk_io
        self.fill()

    def selected_row(self):
        if not self.table.row_count:
            return None
        key = self.table.coordinate_to_cell_key(self.table.cursor_coordinate).row_key.value
        return next((r for r in self.rows if str(r["pid"]) == key), None)

    def fill(self):
        table = self.table
        selected = self.selected_row()
        x, y = table.scroll_x, table.scroll_y
        table.clear(columns=True)
        for key, title, width, _ in COLUMNS:
            arrow = (" ▼" if self.reverse else " ▲") if key == self.sort_key else ""
            table.add_column(title + arrow, width=width, key=key)
        rows = [r for r in self.rows if self.search_term in f"{r['name']} {r['user']} {r['pid']}".lower()]
        rows.sort(key=lambda r: v.lower() if isinstance(v := r[self.sort_key], str) else v, reverse=self.reverse)
        for r in rows:
            cells = (r["name"], r["user"], f"{r['cpu']:.2f}", str(r["pid"]),
                     size(r["mem"]) if r["mem"] else "N/A",
                     size(r["rtotal"]) if r["rtotal"] else "N/A",
                     size(r["wtotal"]) if r["wtotal"] else "N/A",
                     f"{size(r['rrate'], 1024)}/s" if r["rrate"] else "N/A",
                     f"{size(r['wrate'], 1024)}/s" if r["wrate"] else "N/A",
                     priority(r["nice"]))
            # Text() stops names containing [brackets] being read as markup
            table.add_row(*map(Text, cells), key=str(r["pid"]))
        if selected and any(r["pid"] == selected["pid"] for r in rows):
            table.move_cursor(row=table.get_row_index(str(selected["pid"])), scroll=False)
        table.scroll_to(x, y, animate=False, force=True, immediate=True)

    def sample(self):
        cpus = psutil.cpu_percent(percpu=True)
        self.cpu_graph.push(cpus)
        self.legends[0].update("   ".join(
            f"[{COLORS[i % len(COLORS)]}]■[/] CPU{i + 1} {v:5.1f}%" for i, v in enumerate(cpus)))
        memory, swap = psutil.virtual_memory(), psutil.swap_memory()
        used = memory.total - memory.available
        self.mem_graph.push([used * 100 / memory.total, swap.percent])
        swap_text = f"{size(swap.used)} ({swap.percent:.1f}%) of {size(swap.total)}" if swap.total else "not available"
        self.legends[1].update(
            f"[#ab1852]■[/] Memory {size(used)} ({used * 100 / memory.total:.1f}%) of {size(memory.total)}"
            f"   Cache {size(memory.cached)}\n[#49a835]■[/] Swap {swap_text}")
        counters = [c for name, c in psutil.net_io_counters(pernic=True).items() if name != "lo"]
        now = time.monotonic()
        received, sent = sum(c.bytes_recv for c in counters), sum(c.bytes_sent for c in counters)
        old_time, old_in, old_out = self.last_net or (now - 1, received, sent)
        down, up = (max(received - old_in, 0) / (now - old_time), max(sent - old_out, 0) / (now - old_time))
        self.last_net = (now, received, sent)
        self.net_graph.push([down, up])
        self.legends[2].update(
            f"[#2d7db3]■[/] Receiving {size(down, 1024)}/s   Total Received {size(received, 1024)}\n"
            f"[#ee1d00]■[/] Sending {size(up, 1024)}/s   Total Sent {size(sent, 1024)}")

    def disks(self):
        cursor = self.fs.cursor_row
        self.fs.clear()
        for part in psutil.disk_partitions():
            try:
                use = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue
            filled = round(use.percent / 10)
            self.fs.add_row(*map(Text, (
                part.device, part.mountpoint, part.fstype, size(use.total), size(use.free),
                f"{size(use.used):>9} {'█' * filled}{'░' * (10 - filled)} {use.percent:.0f}%")))
        self.fs.move_cursor(row=cursor, scroll=False)

    def on_data_table_header_selected(self, event):
        if event.data_table is not self.table:
            return
        key = event.column_key.value
        self.reverse = not self.reverse if key == self.sort_key else next(c[3] for c in COLUMNS if c[0] == key)
        self.sort_key = key
        self.fill()

    def on_button_pressed(self, event):
        if event.button.id == "end":
            self.action_signal("SIGTERM")

    def on_input_changed(self, event):
        self.search_term = event.value.lower()
        self.fill()

    def on_input_submitted(self):
        self.table.focus()

    def action_search(self):
        if len(self.screen_stack) == 1 and self.tabbed.active == "processes":
            self.search.display = True
            self.search.focus()

    def action_close_search(self):
        self.search.value = ""
        self.search.display = False
        self.table.focus()

    def action_all(self):
        self.show_all = not self.show_all
        self.scan()
        self.notify("All Processes" if self.show_all else "My Processes")

    def action_signal(self, name):
        # Only act on what is visible: processes tab, no dialog already open
        if len(self.screen_stack) > 1 or self.tabbed.active != "processes":
            return
        row = self.selected_row()
        if not row:
            return
        process = row["proc"]

        def send(confirmed=True):
            if not confirmed:
                return
            try:
                process.send_signal(getattr(signal, name))  # psutil refuses reused PIDs
            except psutil.NoSuchProcess:
                self.notify("That process has already exited")
            except psutil.AccessDenied:
                self.notify("Not permitted: that process belongs to another user", severity="error")
            self.set_timer(0.5, self.scan)

        if name == "SIGCONT":
            send()
        elif process.pid == os.getpid():
            self.notify("That is this System Monitor. Press q to quit.")
        else:
            verb = {"SIGTERM": "end", "SIGKILL": "kill", "SIGSTOP": "stop"}[name]
            self.push_screen(Confirm(f"Are you sure you want to {verb} “{row['name']}” (PID: {process.pid})?"), send)


if __name__ == "__main__":
    SystemMonitor().run()
