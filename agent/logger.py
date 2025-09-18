from rich.console import Console
from rich.theme import Theme

_console = Console(theme=Theme({
    "info": "cyan",
    "ok": "green",
    "warn": "yellow",
    "err": "bold red"
}))

def info(msg: str): _console.print(f"[info] {msg}")
def ok(msg: str): _console.print(f"[ok] {msg}")
def warn(msg: str): _console.print(f"[warn] {msg}")
def err(msg: str): _console.print(f"[err] {msg}")
def console(): return _console
