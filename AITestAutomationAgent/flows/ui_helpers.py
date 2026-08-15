"""Shared CLI picker helpers used by more than one flow in this project."""


def choose_from_list(items, label: str, allow_skip: bool = False):
    """Single selection - pick exactly one item by number."""
    for i, item in enumerate(items, start=1):
        print(f"  {i}. {item.name} (id: {item.id})")
    skip_note = " (or 0 to skip)" if allow_skip else ""
    while True:
        choice = input(f"Select a {label} by number{skip_note}: ").strip()
        if allow_skip and choice == "0":
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            return items[int(choice) - 1]
        print("Invalid selection, try again.")


def choose_multiple_from_list(items, label: str, require_at_least_one: bool = False):
    """
    Multi-selection - pick one or more items via comma-separated numbers,
    e.g. "1,3,5". If require_at_least_one is False, Enter with no input skips
    entirely (returns an empty list). If True, empty input re-prompts instead
    of being accepted.
    """
    for i, item in enumerate(items, start=1):
        print(f"  {i}. {item.name} (id: {item.id})")

    if require_at_least_one:
        print(f"Enter {label} numbers separated by commas (e.g. 1,3,5). At least one is required.")
    else:
        print(f"Enter {label} numbers separated by commas (e.g. 1,3,5), or press Enter to skip.")

    while True:
        raw = input(f"Select {label}(s): ").strip()
        if not raw:
            if require_at_least_one:
                print(f"At least one {label} is required - please enter a number.")
                continue
            return []

        parts = [p.strip() for p in raw.split(",") if p.strip()]
        indices: list[int] = []
        valid = True
        for p in parts:
            if not p.isdigit() or not (1 <= int(p) <= len(items)):
                print(f"'{p}' is not a valid number in range 1-{len(items)}. Try again.")
                valid = False
                break
            indices.append(int(p))

        if not valid:
            continue

        seen = set()
        unique_indices = [i for i in indices if not (i in seen or seen.add(i))]
        return [items[i - 1] for i in unique_indices]
