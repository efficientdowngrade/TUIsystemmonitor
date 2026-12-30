# Terminal System Monitor

A terminal version of the Linux Mint Cinnamon System Monitor, written in Python with [Textual](https://github.com/Textualize/textual) and [psutil](https://github.com/giampaolo/psutil).

It covers the core of the original rather than every feature. It is an independent project, not affiliated with Linux Mint or GNOME.

## Features

- **Processes:** name, user, % CPU, ID, memory, disk read/write and priority. Sort by any column, search, and end, kill, stop or continue a process.
- **Resources:** 60-second graphs of CPU (per core), memory and swap, and network traffic.
- **File Systems:** device, directory, type, total, available and used space.

The process list refreshes every 3 seconds, the graphs every second and the file systems every 5 seconds.

## Requirements

- Linux
- Python 3.9 or newer, with the `venv` module (`sudo apt install python3-venv` if it is missing on Debian-based systems)
- An internet connection for the first run

## Running it

Download or clone this repository, then from its folder:

```sh
sh run.sh
```

The first run creates a virtual environment in `.venv` and installs Textual 8.2.8 and psutil. A maximised terminal window works best, as the process table is wide.

## Controls

Click the tabs to switch views, and click a column header to sort.

| Key | Action |
| --- | --- |
| `Ctrl+F` | Search by name, user or ID |
| `Esc` | Close the search |
| `a` | Switch between your processes and all processes |
| `Ctrl+E` or `Delete` | End the selected process |
| `Ctrl+K` | Kill the selected process |
| `Ctrl+S` | Stop (pause) the selected process |
| `Ctrl+C` | Continue a stopped process |
| `q` | Quit |

Ending, killing and stopping ask for confirmation first.

## Limitations

- No tree view, right-click menu, process properties, memory maps, open files, priority or CPU affinity controls, or preferences.
- You can't end other users' processes, as there is no administrator password prompt.
- Disk activity shows `N/A` when it is zero or the app isn't allowed to read it.

## Testing

Smoke-tested on Ubuntu 24.04 with Python 3.12. It has not yet been tried on a Cinnamon desktop.
