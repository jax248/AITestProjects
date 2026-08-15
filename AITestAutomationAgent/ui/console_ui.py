"""
Single shared Rich `Console` instance plus every display/prompt helper used
across this project. Per the baseline convention, flows are built against
this module from the start - there should be no bare `print()`/`input()`
calls anywhere in the codebase once this is adopted.

Generic helpers here (header/menu/pickers/spinner/status messages/confirm/
ask) are reusable as-is by any sibling agent project. Domain-specific
renderers (here: `print_generated_script`) are specific to what this project
displays and follow the same panel-plus-table pattern - a new agent would
add its own equivalent for whatever structured content it shows.
"""

from contextlib import contextmanager
from typing import Iterator, List, Optional, Sequence

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.syntax import Syntax
from rich.table import Table

console = Console()


# --------------------------------------------------------------------------
# Section headers / menus
# --------------------------------------------------------------------------


def print_header(title: str) -> None:
    """A console.rule() section divider."""
    console.rule(f"[bold cyan]{title}[/bold cyan]")


def print_menu(title: str, options: Sequence[str]) -> None:
    """A bordered panel with a numbered options table."""
    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column("num", style="bold cyan", justify="right")
    table.add_column("label")
    for i, option in enumerate(options, start=1):
        table.add_row(f"{i}.", option)
    console.print(Panel(table, title=title, border_style="cyan", expand=False))


# --------------------------------------------------------------------------
# Pickers
# --------------------------------------------------------------------------


def choose_from_list(items: Sequence, label: str, allow_skip: bool = False):
    """Single selection - renders a Rich table of `.name`/`.id` items, prompts
    for a single numeric choice, re-prompts on invalid input."""
    table = Table(box=None, padding=(0, 1))
    table.add_column("#", style="bold cyan", justify="right")
    table.add_column("name")
    table.add_column("id", style="dim")
    for i, item in enumerate(items, start=1):
        table.add_row(str(i), item.name, str(item.id))
    console.print(table)

    skip_note = " (or 0 to skip)" if allow_skip else ""
    while True:
        choice = Prompt.ask(f"Select a {label} by number{skip_note}").strip()
        if allow_skip and choice == "0":
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            return items[int(choice) - 1]
        print_error("Invalid selection, try again.")


def choose_multiple_from_list(
    items: Sequence,
    label: str,
    require_at_least_one: bool = False,
    allow_back: bool = False,
):
    """Multi-selection - same table rendering as choose_from_list(), but
    comma-separated multi-select (e.g. "1,3,5"). If require_at_least_one is
    False, Enter with no input skips entirely (returns an empty list). If
    True, empty input re-prompts instead of being accepted.

    If allow_back is True, entering "0" alone returns None instead of a list
    - callers use that to distinguish "go back to the main menu" from "made
    a selection" (an empty list) or "no selection made yet" (re-prompt)."""
    table = Table(box=None, padding=(0, 1))
    table.add_column("#", style="bold cyan", justify="right")
    table.add_column("name")
    table.add_column("id", style="dim")
    for i, item in enumerate(items, start=1):
        table.add_row(str(i), item.name, str(item.id))
    console.print(table)

    if require_at_least_one:
        note = f"Enter {label} numbers separated by commas (e.g. 1,3,5). At least one is required."
    else:
        note = f"Enter {label} numbers separated by commas (e.g. 1,3,5), or press Enter to skip."
    if allow_back:
        note += " Enter 0 to go back to the main menu."
    print_info(note)

    while True:
        raw = Prompt.ask(f"Select {label}(s)", default="").strip()

        if allow_back and raw == "0":
            return None

        if not raw:
            if require_at_least_one:
                print_error(f"At least one {label} is required - please enter a number.")
                continue
            return []

        parts = [p.strip() for p in raw.split(",") if p.strip()]
        indices: List[int] = []
        valid = True
        for p in parts:
            if not p.isdigit() or not (1 <= int(p) <= len(items)):
                print_error(f"'{p}' is not a valid number in range 1-{len(items)}. Try again.")
                valid = False
                break
            indices.append(int(p))

        if not valid:
            continue

        seen = set()
        unique_indices = [i for i in indices if not (i in seen or seen.add(i))]
        return [items[i - 1] for i in unique_indices]


# --------------------------------------------------------------------------
# Progress
# --------------------------------------------------------------------------


@contextmanager
def spinner(message: str) -> Iterator[None]:
    """Context manager wrapping console.status(...) - use for any awaited
    call that takes a moment (MCP fetch, Gemini generation)."""
    with console.status(f"[cyan]{message}[/cyan]", spinner="dots"):
        yield


# --------------------------------------------------------------------------
# Status messages
# --------------------------------------------------------------------------


def print_error(message: str) -> None:
    console.print(f"[bold red]✖[/bold red] {message}")


def print_warning(message: str) -> None:
    console.print(f"[bold yellow]![/bold yellow] {message}")


def print_success(message: str) -> None:
    console.print(f"[bold green]✔[/bold green] {message}")


def print_info(message: str) -> None:
    console.print(f"[cyan]ℹ[/cyan] {message}")


# --------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------


def confirm(prompt: str) -> bool:
    """y/n prompt, returns bool."""
    return Confirm.ask(prompt)


def ask(prompt: str, default: Optional[str] = None) -> str:
    """Free-text prompt, returns stripped string."""
    if default is not None:
        result = Prompt.ask(prompt, default=default)
    else:
        result = Prompt.ask(prompt)
    return result.strip()


# --------------------------------------------------------------------------
# Domain-specific renderers
# --------------------------------------------------------------------------


def print_generated_script(filename: str, script: str) -> None:
    """Renders a generated Playwright/TypeScript file: a header panel with
    the suggested filename, then the script body as syntax-highlighted TS."""
    console.print(
        Panel(f"[bold]{filename}[/bold]", title="Suggested filename", border_style="green")
    )
    console.print(Syntax(script, "typescript", theme="ansi_dark", line_numbers=True))