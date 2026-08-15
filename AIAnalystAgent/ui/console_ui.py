"""
Single shared Rich `Console()` instance plus every console output/input
helper used across this project. No flow, agent, or ado_mcp module calls bare
`print()`/`input()` - everything routes through here, built from the start
rather than retrofitted (retrofitting a plain-text app onto Rich later is a
full pass through every flow file).

Generic helpers (print_header, print_menu, choose_from_list,
choose_multiple_from_list, spinner, print_error/warning/success/info,
confirm, ask, print_progress) are reusable as-is by any sibling project.
The three `print_<flow>_*` renderers at the bottom are specific to this
project's own output shapes (ambiguity findings, risk ranking, traceability
summary) - a new agent would add its own equivalents here following the same
panel-plus-table pattern.
"""

from contextlib import contextmanager
from typing import Dict, List, Optional, Sequence, Tuple

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from models.ado_test_common import WorkItemFull, WorkItemLink
from models.ambiguity import AmbiguityReport
from models.risk import RiskScoredItem

console = Console()


# ---------------------------------------------------------------------------
# Generic helpers - reusable as-is
# ---------------------------------------------------------------------------


def print_header(title: str) -> None:
    console.print()
    console.rule(f"[bold cyan]{title}[/bold cyan]")


def print_menu(title: str, options: Sequence[Tuple[str, str]]) -> None:
    """options: sequence of (key, label) pairs, e.g. [("1", "Recommend UAT Scenarios"), ...]"""
    table = Table.grid(padding=(0, 2))
    table.add_column(justify="right", style="bold cyan")
    table.add_column()
    for key, label in options:
        table.add_row(f"{key}.", label)
    console.print(Panel(table, title=f"[bold]{title}[/bold]", border_style="cyan", expand=False))


def _render_picker_table(items: Sequence) -> None:
    table = Table(show_header=True, header_style="bold cyan", box=None)
    table.add_column("#", justify="right")
    table.add_column("Name")
    table.add_column("ID", style="dim")
    for i, item in enumerate(items, start=1):
        table.add_row(str(i), item.name, str(item.id))
    console.print(table)


def choose_from_list(items: Sequence, label: str, allow_skip: bool = False):
    """Single selection - pick exactly one item by number. Renders a Rich
    table of `.name`/`.id` items, re-prompts on invalid input."""
    _render_picker_table(items)

    skip_note = " (or 0 to skip)" if allow_skip else ""
    while True:
        choice = console.input(f"[bold]Select a {label} by number{skip_note}: [/bold]").strip()
        if allow_skip and choice == "0":
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            return items[int(choice) - 1]
        print_error("Invalid selection, try again.")


def choose_multiple_from_list(
    items: Sequence, label: str, require_at_least_one: bool = False
) -> List:
    """
    Multi-selection - pick one or more items via comma-separated numbers,
    e.g. "1,3,5". If require_at_least_one is False, Enter with no input skips
    entirely (returns an empty list). If True, empty input re-prompts instead
    of being accepted.
    """
    _render_picker_table(items)

    if require_at_least_one:
        print_info(f"Enter {label} numbers separated by commas (e.g. 1,3,5). At least one is required.")
    else:
        print_info(f"Enter {label} numbers separated by commas (e.g. 1,3,5), or press Enter to skip.")

    while True:
        raw = console.input(f"[bold]Select {label}(s): [/bold]").strip()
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


@contextmanager
def spinner(message: str):
    """Context manager wrapping console.status(...) - use for any awaited
    call that takes a moment (MCP fetch, Gemini generation)."""
    with console.status(f"[bold cyan]{message}[/bold cyan]", spinner="dots"):
        yield


def print_progress(current: int, total: int, message: str) -> None:
    """One line of an in-progress N-of-M loop (e.g. fetching item 4 of 27)."""
    console.print(f"  [dim]\\[{current}/{total}][/dim] {message}")


def print_error(message: str) -> None:
    console.print(f"[bold red]\u2717[/bold red] {message}")


def print_warning(message: str) -> None:
    console.print(f"[bold yellow]![/bold yellow] {message}")


def print_success(message: str) -> None:
    console.print(f"[bold green]\u2713[/bold green] {message}")


def print_info(message: str) -> None:
    console.print(f"[cyan]i[/cyan] {message}")


def confirm(prompt: str, default: bool = False) -> bool:
    """y/n prompt, returns bool."""
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = console.input(f"{prompt} {suffix}: ").strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print_error("Please answer y or n.")


def ask(prompt: str, default: Optional[str] = None) -> str:
    """Free-text prompt, returns stripped string."""
    suffix = f" [{default}]" if default is not None else ""
    raw = console.input(f"{prompt}{suffix}: ").strip()
    return raw if raw else (default or "")


# ---------------------------------------------------------------------------
# Domain-specific renderers - one per this project's flow output shapes
# ---------------------------------------------------------------------------

_FINDING_STYLE = {
    "ambiguity": ("yellow", "AMBIGUITY"),
    "missing_criteria": ("red", "MISSING CRITERIA"),
    "conflict": ("magenta", "CONFLICT"),
    "open_question": ("blue", "OPEN QUESTION"),
}


def print_ambiguity_report(report: AmbiguityReport) -> None:
    """Flow 2 - grouped panel per user story with a findings table underneath."""
    print_header("Ambiguity & Gap Findings")

    if not any(r.findings for r in report.results):
        print_success("No findings - all reviewed user stories look clear and complete.")
        return

    for result in report.results:
        title = f"User Story {result.user_story_id}: {result.user_story_title}"

        if not result.findings:
            console.print(Panel("(no findings)", title=title, border_style="green", title_align="left"))
            continue

        table = Table(show_header=True, header_style="bold", box=None, padding=(0, 1))
        table.add_column("Category", no_wrap=True)
        table.add_column("Finding")
        table.add_column("Quoted text", style="dim italic")
        for f in result.findings:
            style, label = _FINDING_STYLE.get(f.category.value, ("white", f.category.value.upper()))
            table.add_row(f"[{style}]{label}[/{style}]", f.description, f'"{f.quoted_source_text}"')

        console.print(Panel(table, title=title, border_style="cyan", title_align="left"))


_RISK_STYLE = {5: "bold red", 4: "red", 3: "yellow", 2: "green", 1: "dim green"}


def print_risk_table(ranked: List[RiskScoredItem], priority_by_id: Dict[str, str]) -> None:
    """Flow 3 - ranked risk table, color-coded by score, highest risk first."""
    print_header("Risk-Ranked Test Cases (highest risk first)")

    if not ranked:
        print_warning("No ranking produced.")
        return

    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("Risk", justify="center")
    table.add_column("Priority", justify="center")
    table.add_column("Title")
    table.add_column("Rationale")

    for item in ranked:
        style = _RISK_STYLE.get(item.risk_score, "white")
        priority = priority_by_id.get(item.id, "unknown")
        table.add_row(f"[{style}]{item.risk_score}[/{style}]", str(priority), item.title, item.rationale)

    console.print(table)


def print_traceability_summary(
    uncovered_stories: List[WorkItemFull],
    orphaned_cases: List[WorkItemFull],
    broken_links: List[Tuple[WorkItemFull, WorkItemLink]],
    uncovered_bugs: List[WorkItemFull],
) -> None:
    """Flow 4 - a summary-counts panel up top, then one table per category."""
    print_header("Traceability & Coverage Summary")

    summary = Table.grid(padding=(0, 2))
    summary.add_column(style="bold")
    summary.add_column(justify="right")
    summary.add_row("User stories with no linked test case", str(len(uncovered_stories)))
    summary.add_row("Orphaned test cases (no requirement)", str(len(orphaned_cases)))
    summary.add_row("Broken links", str(len(broken_links)))
    summary.add_row("Bugs in areas with no test coverage", str(len(uncovered_bugs)))
    console.print(Panel(summary, border_style="cyan"))

    _print_work_item_section("User stories with no linked test case", uncovered_stories)
    _print_work_item_section("Orphaned test cases (no linked requirement)", orphaned_cases)
    _print_broken_links_section(broken_links)
    _print_bug_area_section(uncovered_bugs)


def _print_work_item_section(title: str, items: List[WorkItemFull]) -> None:
    console.print()
    if not items:
        console.print(f"[bold]{title}[/bold]: [green]None.[/green]")
        return
    table = Table(title=title, title_justify="left", show_header=True, header_style="bold cyan")
    table.add_column("ID", justify="right")
    table.add_column("Title")
    for item in items:
        table.add_row(item.id, item.title)
    console.print(table)


def _print_broken_links_section(broken_links: List[Tuple[WorkItemFull, WorkItemLink]]) -> None:
    console.print()
    if not broken_links:
        console.print("[bold]Broken links[/bold]: [green]None.[/green]")
        return
    table = Table(title="Broken links", title_justify="left", show_header=True, header_style="bold red")
    table.add_column("ID", justify="right")
    table.add_column("Title")
    table.add_column("Broken link")
    for item, link in broken_links:
        table.add_row(item.id, item.title, f"-> #{link.target_id} ({link.rel})")
    console.print(table)


def _print_bug_area_section(uncovered_bugs: List[WorkItemFull]) -> None:
    console.print()
    if not uncovered_bugs:
        console.print("[bold]Bugs tied to areas with no test coverage[/bold]: [green]None.[/green]")
        return
    table = Table(
        title="Bugs tied to areas with no test coverage",
        title_justify="left",
        show_header=True,
        header_style="bold yellow",
    )
    table.add_column("ID", justify="right")
    table.add_column("Title")
    table.add_column("Area")
    for item in uncovered_bugs:
        table.add_row(item.id, item.title, item.area_path or "")
    console.print(table)
