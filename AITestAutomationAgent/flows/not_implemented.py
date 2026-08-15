"""Generic stub for menu options that are placeholders in this version -
they're listed in the menu to show the intended scope of the AITestAutomation
CLI, but only option 2 (Automation Script Generation) is wired up so far."""

from ui.console_ui import print_header, print_warning


async def run(option_name: str) -> None:
    print_header(option_name)
    print_warning("Not Implemented Yet.")