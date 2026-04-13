"""CLI entry point for ASIN Analyzer."""
import json
import click
from rich.console import Console
from pathlib import Path

console = Console()


@click.group()
@click.version_option(version="0.1.0", prog_name="Amz ASIN Analyzer")
def cli():
    """Amz ASIN Analyzer — competitive intelligence for Amazon sellers."""
    pass


@cli.command()
@click.argument("asin")
@click.option("--days", "-d", default=14, help="Days of history to analyze")
@click.option("--json-output", "-j", is_flag=True, help="Output raw JSON")
@click.option("--save", "-s", type=click.Path(), help="Save report to file")
def analyze(asin, days, json_output, save):
    """Run full competitive analysis on an ASIN."""
    from .analysis.analyzer import analyze_asin, format_report_text

    console.print(f"Analyzing {asin} ({days} days of history)...\n")

    with console.status("[bold green]Pulling data from Keepa + SP-API..."):
        report = analyze_asin(asin, days_back=days)

    if json_output:
        # Serialize datetimes
        output = json.dumps(report, indent=2, default=str)
        if save:
            Path(save).write_text(output)
            console.print(f"[green]Saved to {save}[/]")
        else:
            print(output)
    else:
        text = format_report_text(report)
        console.print(text)
        if save:
            Path(save).write_text(text)
            console.print(f"\n[green]Saved to {save}[/]")

    tokens = report.get("keepa_tokens_left", "?")
    console.print(f"\n[dim]Keepa tokens remaining: {tokens}[/]")


@cli.command()
def setup():
    """Interactive first-time setup."""
    from rich.prompt import Prompt

    console.print("[bold]Amz ASIN Analyzer — Setup[/]\n")

    env_path = Path(".env")
    if env_path.exists():
        console.print("[green].env already exists[/]")
        return

    keepa_key = Prompt.ask("Keepa API Key")
    refresh_token = Prompt.ask("SP-API Refresh Token")
    client_id = Prompt.ask("SP-API Client ID")
    client_secret = Prompt.ask("SP-API Client Secret")
    seller_id = Prompt.ask("Seller ID")
    marketplace = Prompt.ask("Marketplace ID", default="ATVPDKIKX0DER")

    env_path.write_text(
        f"KEEPA_API_KEY={keepa_key}\n"
        f"SP_API_REFRESH_TOKEN={refresh_token}\n"
        f"SP_API_CLIENT_ID={client_id}\n"
        f"SP_API_CLIENT_SECRET={client_secret}\n"
        f"SP_API_SELLER_ID={seller_id}\n"
        f"SP_API_MARKETPLACE_ID={marketplace}\n"
    )
    console.print("[green]Created .env[/]")


def main():
    cli()


if __name__ == "__main__":
    main()
