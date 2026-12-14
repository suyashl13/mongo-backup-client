from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.theme import Theme

_theme = Theme(
    {
        "success": "bold green",
        "warning": "bold yellow",
        "error": "bold red",
        "accent": "cyan",
        "muted": "dim",
    }
)

console = Console(theme=_theme, highlight=False)


def format_bytes(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024.0:
            return f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} TB"


def print_header(subtitle: str) -> None:
    content = f"[bold cyan]🍃  MongoDB Backup Client[/bold cyan]\n[muted]{subtitle}[/muted]"
    console.print(Panel(content, border_style="cyan", padding=(0, 2)))
    console.print()


def print_section(title: str) -> None:
    console.print(Rule(f"[bold] {title} [/bold]", style="dim cyan"))
    console.print()
