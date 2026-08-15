"""
Shared Rich-based console UI for this app - a single Console instance plus
helpers for menus, item pickers, test case display, spinners, and styled
messages. Every flow imports from here rather than using bare print()/input(),
so the whole app has one consistent look.
"""

import contextlib
from typing import Iterator, List, Optional

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

console = Console()


def print_header(title: str) -> None:
    console.print()
    console.rule(f"[bold cyan]{title}[/bold cyan]", style="cyan")


def print_menu(title: str, options: List[tuple]) -> None:
    """options: list of (key, label) tuples, e.g. [("1", "Generate Test Cases"), ...]"""
    table = Table(show_header=False, box=box.SIMPLE, padding=(0, 1))
    table.add_column(style="bold cyan", width=4, justify="right")
    table.add_column()
    for key, label in options:
        table.add_row(f"{key}.", label)
    console.print(Panel(table, title=f"[bold]{title}[/bold]", border_style="cyan", expand=False))


def print_error(message: str) -> None:
    console.print(f"[bold red]✖[/bold red] {message}")


def print_success(message: str) -> None:
    console.print(f"[bold green]✔[/bold green] {message}")


def print_warning(message: str) -> None:
    console.print(f"[bold yellow]![/bold yellow] {message}")


def print_info(message: str) -> None:
    console.print(f"[dim]{message}[/dim]")


@contextlib.contextmanager
def spinner(message: str) -> Iterator[None]:
    with console.status(f"[bold cyan]{message}[/bold cyan]", spinner="dots"):
        yield


def _render_item_table(items, id_header: str = "ID") -> Table:
    table = Table(box=box.SIMPLE_HEAVY, border_style="blue", header_style="bold blue")
    table.add_column("#", style="bold cyan", width=4, justify="right")
    table.add_column("Name")
    table.add_column(id_header, style="dim")
    for i, item in enumerate(items, start=1):
        table.add_row(str(i), item.name, str(item.id))
    return table


def choose_from_list(items, label: str, allow_skip: bool = False):
    """Single selection - pick exactly one item by number."""
    console.print(_render_item_table(items))
    skip_note = " (or 0 to skip)" if allow_skip else ""
    while True:
        choice = Prompt.ask(f"Select a {label} by number{skip_note}").strip()
        if allow_skip and choice == "0":
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            return items[int(choice) - 1]
        print_error("Invalid selection, try again.")


def choose_multiple_from_list(
    items, label: str, require_at_least_one: bool = False, allow_back: bool = False
):
    """
    Multi-selection - pick one or more items via comma-separated numbers,
    e.g. "1,3,5". If require_at_least_one is False, Enter with no input skips
    entirely (returns an empty list). If True, empty input re-prompts instead
    of being accepted. If allow_back is True, entering "0" returns None - a
    distinct sentinel from the empty-list skip case, meaning "the caller
    should abandon this flow and go back" rather than "proceed with nothing
    selected."
    """
    console.print(_render_item_table(items))

    back_note = " Enter 0 to go back to the main menu." if allow_back else ""
    if require_at_least_one:
        print_info(f"Enter {label} numbers separated by commas (e.g. 1,3,5). At least one is required.{back_note}")
    else:
        print_info(f"Enter {label} numbers separated by commas (e.g. 1,3,5), or press Enter to skip.{back_note}")

    while True:
        raw = Prompt.ask(f"Select {label}(s)", default="", show_default=False).strip()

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


def print_test_case(index: int, tc, title_prefix: str = "Test Case") -> None:
    meta_lines = [f"[bold]Objective:[/bold] {tc.objective}"]
    if getattr(tc, "preconditions", None):
        meta_lines.append(f"[bold]Preconditions:[/bold] {tc.preconditions}")
    if getattr(tc, "priority", None):
        meta_lines.append(f"[bold]Priority:[/bold] {tc.priority}")

    steps_table = Table(box=box.SIMPLE, header_style="bold magenta", show_lines=True)
    steps_table.add_column("#", width=3, justify="right")
    steps_table.add_column("Action")
    steps_table.add_column("Expected Result")
    for i, step in enumerate(tc.steps, start=1):
        steps_table.add_row(str(i), step.action, step.expected_result)

    body = "\n".join(meta_lines)
    console.print(
        Panel.fit(
            steps_table,
            title=f"[bold]{title_prefix} {index}: {tc.title}[/bold]",
            subtitle=None,
            border_style="green",
        )
    )
    if meta_lines:
        console.print(Panel(body, border_style="dim", box=box.SIMPLE))


def print_charter(index: int, charter) -> None:
    lines = []
    if getattr(charter, "area", None):
        lines.append(f"[bold]Area:[/bold] {charter.area}")
    lines.append(f"[bold]Mission:[/bold] {charter.mission}")
    lines.append("[bold]Ideas:[/bold]")
    for idea in charter.ideas:
        lines.append(f"  • {idea}")
    console.print(
        Panel("\n".join(lines), title=f"[bold]Charter {index}: {charter.title}[/bold]", border_style="magenta")
    )


def confirm(prompt: str) -> bool:
    answer = Prompt.ask(prompt, choices=["y", "n"], default="n", show_choices=False)
    return answer.strip().lower() == "y"


def ask(prompt: str, default: Optional[str] = None) -> str:
    if default is not None:
        return Prompt.ask(prompt, default=default).strip()
    return Prompt.ask(prompt, default="", show_default=False).strip()