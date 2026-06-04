"""
CLI interface for Jupiter Resonance.
Uses Rich for beautiful terminal output.
"""

import os
import sys
import time
import logging
from typing import Optional

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.layout import Layout
from rich.live import Live
from rich.text import Text
from rich import box

from .api_client import JupiterClient
from .strategy_engine import StrategyEngine
from .utils import (
    KNOWN_TOKEN_MINTS,
    SIMULATED_LEND_POOLS,
    RISK_CATEGORIES,
    format_usd,
    format_apy,
)

console = Console()
logger = logging.getLogger("resonance")


# ANSI colors
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
CYAN = "\033[96m"
BOLD = "\033[1m"
RESET = "\033[0m"


def print_header():
    """Print the Jupiter Resonance header."""
    header = f"""
{BOLD}{CYAN}▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓{RESET}
{BOLD}{CYAN}▓{RESET}                                                                             {BOLD}{CYAN}▓{RESET}
{BOLD}{CYAN}▓{RESET}     {BOLD}JUPITER RESONANCE v1.0{RESET}                                            {BOLD}{CYAN}▓{RESET}
{BOLD}{CYAN}▓{RESET}     {YELLOW}Yield-Aware Strategy Analyzer{RESET}                                     {BOLD}{CYAN}▓{RESET}
{BOLD}{CYAN}▓{RESET}     Built for Jupiter 'Not Your Regular Bounty'                                 {BOLD}{CYAN}▓{RESET}
{BOLD}{CYAN}▓{RESET}                                                                             {BOLD}{CYAN}▓{RESET}
{BOLD}{CYAN}▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓{RESET}
"""
    console.print(header)


def cmd_analyze(api_key: Optional[str] = None, target_token: Optional[str] = None,
                deposit: float = 1000.0, risk: str = "moderate"):
    """Analyze market and generate strategies."""
    print_header()

    client = JupiterClient(api_key)

    if client.api_key:
        console.print(f"[bold green]Using API key mode[/bold green]")
    else:
        console.print("[bold yellow]Keyless mode (0.5 RPS)[/bold yellow]")

    engine = StrategyEngine(client, risk_profile=risk)

    # Check API connectivity
    console.print("\n[bold]Checking Jupiter API connectivity...[/bold]")
    major_mints = [KNOWN_TOKEN_MINTS["SOL"], KNOWN_TOKEN_MINTS["USDC"]]
    prices = engine.price_client.get_prices(major_mints)

    if prices:
        sol_data = prices.get(KNOWN_TOKEN_MINTS["SOL"], {})
        sol_price = sol_data.get("price", "unknown")
        console.print(f"  [green]✓ Price API: SOL @ ${sol_price}[/green]")
    else:
        console.print(f"  [yellow]⚠ Price API: Using fallback data (no API key or keyless limit)[/yellow]")

    # Market analysis
    console.print("\n[bold]Analyzing Jupiter market...[/bold]")
    market = engine.analyze_market()

    # Sentiment
    sentiment_map = {
        "bullish": "🟢 BULLISH",
        "slightly_bullish": "🟢 Slightly Bullish",
        "neutral": "⚪ NEUTRAL",
        "slightly_bearish": "🔴 Slightly Bearish",
        "bearish": "🔴 BEARISH",
    }
    sentiment_str = sentiment_map.get(market["sentiment"], "⚪ Unknown")
    console.print(f"  Market Sentiment: [bold]{sentiment_str}[/bold]")

    # Lend pools overview
    if market["lend_pools"]:
        console.print("\n[bold]Lending Pool Overview (Jupiter Lend Earn)[/bold]")
        lend_table = Table(box=box.ROUNDED)
        lend_table.add_column("Pool", style="cyan")
        lend_table.add_column("Supply APY", justify="right")
        lend_table.add_column("Borrow APY", justify="right")
        lend_table.add_column("Utilization", justify="right")
        lend_table.add_column("Total Deposits", justify="right")

        for mint, pool in market["lend_pools"].items():
            lend_table.add_row(
                pool.get("symbol", "Unknown"),
                format_apy(pool["supply_apy"]),
                f"{pool['borrow_apy']:.1f}%",
                f"{pool['utilization']*100:.0f}%",
                format_usd(pool["total_deposits_usd"]),
            )
        console.print(lend_table)

    # Find best stablecoin pool
    best_apy = 0
    best_pool_name = "N/A"
    for mint, pool in market["lend_pools"].items():
        sym = pool.get("symbol", "")
        if sym in ("USDC", "USDT") and pool["supply_apy"] > best_apy:
            best_apy = pool["supply_apy"]
            best_pool_name = sym

    # Yield budget
    yearly_yield = deposit * (best_apy / 100)
    weekly_yield = yearly_yield / 52

    yield_panel = Panel(
        f"[bold]Deposit:[/bold] ${deposit:.2f} in [cyan]{best_pool_name}[/cyan] @ [green]{best_apy:.1f}% APY[/green]\n"
        f"[bold]Yearly Yield:[/bold] ${yearly_yield:.2f}\n"
        f"[bold]Weekly Yield:[/bold] ${weekly_yield:.2f}\n"
        f"[bold]12-Week Budget:[/bold] ${yearly_yield * 12/52:.2f}",
        title="💰 Yield Funding Budget",
        border_style="green",
    )
    console.print(yield_panel)

    # Generate strategies
    if target_token:
        mint = resolve_token(target_token)
        if mint:
            target_tokens = [mint]
        else:
            console.print(f"[red]Unknown token: {target_token}[/red]")
            return
    else:
        target_tokens = None

    console.print(f"\n[bold]Generating strategies for risk profile: {risk}[/bold]")
    strategies = engine.generate_strategies(
        target_tokens=target_tokens,
        stablecoin_deposit=deposit,
    )

    if not strategies:
        console.print("[red]No strategies generated. Check API connectivity.[/red]")
        return

    # Display strategies
    strategy_table = Table(box=box.ROUNDED, title="📊 Recommended YEDCA Strategies")
    strategy_table.add_column("Rank", style="bold", justify="right")
    strategy_table.add_column("Token", style="cyan")
    strategy_table.add_column("Price", justify="right")
    strategy_table.add_column("24h Change", justify="right")
    strategy_table.add_column("Volatility", justify="right")
    strategy_table.add_column("Entry Score", justify="right")
    strategy_table.add_column("Strategy Score", justify="right")
    strategy_table.add_column("Trigger Price", justify="right")
    strategy_table.add_column("Target", justify="right")
    strategy_table.add_column("Budget", justify="right")

    for i, s in enumerate(strategies[:8], 1):
        change_str = f"{s['change_24h']:+.1f}%" if s['change_24h'] is not None else "N/A"
        if s['change_24h'] is not None and s['change_24h'] < 0:
            change_str = f"[red]{change_str}[/red]"
        elif s['change_24h'] is not None and s['change_24h'] > 0:
            change_str = f"[green]{change_str}[/green]"

        strategy_table.add_row(
            f"#{i}",
            s['symbol'],
            f"${s['price_usd']:.4f}" if s['price_usd'] < 1 else f"${s['price_usd']:.2f}",
            change_str,
            f"{s['volatility']*100:.1f}%",
            f"{s['entry_score']:.0f}/100",
            f"[bold]{s['strategy_score']:.0f}/100[/bold]",
            f"${s['trigger_buy']:.4f}" if s['trigger_buy'] < 1 else f"${s['trigger_buy']:.2f}",
            f"${s['trigger_sell']:.2f}",
            f"${s['allocation_usd']:.2f}",
        )

    console.print(strategy_table)

    # Trigger recommendations
    triggers = engine.generate_trigger_recommendations(strategies)

    if triggers:
        trigger_panel_content = ""
        for t in triggers:
            trigger_panel_content += (
                f"\n[bold cyan]{t['symbol']}[/bold cyan]: "
                f"Buy @ [green]${t['entry_trigger_price']}[/green] → "
                f"Sell @ [yellow]${t['target_price']}[/yellow] | "
                f"Stop @ [red]${t['stop_loss_price']}[/red]\n"
                f"  Budget: ${t['allocated_budget_usd']:.2f} | "
                f"Confidence: {t['confidence']}\n"
                f"  💡 {t['rationale']}\n"
            )

        console.print(Panel(
            trigger_panel_content,
            title="🎯 Trigger Order Recommendations (Jupiter Trigger API)",
            border_style="cyan",
        ))

    # Summary statistics
    total_budget = sum(s["allocation_usd"] for s in strategies[:5])
    avg_score = sum(s["strategy_score"] for s in strategies[:5]) / min(5, len(strategies))

    console.print(Panel(
        f"[bold]Strategies Generated:[/bold] {len(strategies)}\n"
        f"[bold]Top 5 Average Score:[/bold] {avg_score:.0f}/100\n"
        f"[bold]Total Yield Budget Deployed:[/bold] ${total_budget:.2f}\n"
        f"[bold]Risk Profile:[/bold] {risk}\n"
        f"[bold]Best Lend Pool:[/bold] {best_pool_name} @ {best_apy:.1f}% APY\n"
        f"[bold]APIs Used:[/bold] Price V3 + Tokens V2 + Lend Earn + Trigger",
        title="📈 Analysis Complete",
        border_style="bold cyan",
    ))


def cmd_sniper(api_key: Optional[str] = None, min_drop: float = 5.0,
               max_volatility: float = 0.5, deposit: float = 1000.0):
    """Run volatility sniper scan to find discounted entries."""
    print_header()

    client = JupiterClient(api_key)
    engine = StrategyEngine(client)

    console.print(f"[bold]Running Volatility Sniper Scan[/bold]")
    console.print(f"  Min 24h drop: [red]{min_drop}%[/red]")
    console.print(f"  Max volatility: {max_volatility*100:.0f}%")
    console.print(f"  Budget: ${deposit:.2f}\n")

    # Get prices for all known tokens
    all_mints = list(KNOWN_TOKEN_MINTS.values())
    prices = engine.price_client.get_multiple_prices(all_mints)

    if not prices:
        console.print("[yellow]⚠ Could not fetch prices from API. Using fallback.[/yellow]")

    sniper_results = []
    mint_to_symbol = {v: k for k, v in KNOWN_TOKEN_MINTS.items()}

    for mint, sym in mint_to_symbol.items():
        price_data = prices.get(mint, {})
        if not price_data:
            continue

        price = price_data.get("price", 0)
        change_24h = price_data.get("change24h", 0)
        volume = price_data.get("volume24h", 0)

        if not price or price <= 0:
            continue

        # Check if it meets sniper criteria
        if change_24h and change_24h < -min_drop:
            volatility = engine._estimate_volatility(price_data)
            if volatility <= max_volatility:
                score = entry_zone_score(price, change_24h, volatility)
                entry_price = price * (1 - volatility * 0.3)
                target_price = price * (1 + volatility * 2.0)

                sniper_results.append({
                    "symbol": sym,
                    "price": price,
                    "drop_24h": change_24h,
                    "volatility": volatility,
                    "score": score,
                    "entry_price": entry_price,
                    "target_price": target_price,
                })

    # Sort by biggest drop
    sniper_results.sort(key=lambda r: r["drop_24h"])

    if sniper_results:
        sniper_table = Table(box=box.ROUNDED, title="🎯 Volatility Sniper Targets")
        sniper_table.add_column("Token", style="cyan")
        sniper_table.add_column("Current Price", justify="right")
        sniper_table.add_column("24h Drop", justify="right", style="red")
        sniper_table.add_column("Volatility", justify="right")
        sniper_table.add_column("Score", justify="right")
        sniper_table.add_column("Entry Zone", justify="right")
        sniper_table.add_column("Target", justify="right")

        for r in sniper_results:
            sniper_table.add_row(
                r["symbol"],
                f"${r['price']:.4f}" if r['price'] < 1 else f"${r['price']:.2f}",
                f"{r['drop_24h']:.1f}%",
                f"{r['volatility']*100:.1f}%",
                f"{r['score']:.0f}/100",
                f"${r['entry_price']:.4f}" if r['entry_price'] < 1 else f"${r['entry_price']:.2f}",
                f"${r['target_price']:.2f}",
            )

        console.print(sniper_table)
    else:
        console.print("[yellow]No sniper targets found matching criteria.[/yellow]")

    console.print(f"\n[bold]Analysis complete.[/bold] Found {len(sniper_results)} potential targets.")


def cmd_triggers(api_key: Optional[str] = None, budget: float = 1000.0,
                 stablecoin: str = "USDC"):
    """Generate trigger order recommendations."""
    print_header()

    client = JupiterClient(api_key)
    engine = StrategyEngine(client)

    console.print(f"[bold]Generating Trigger Order Recommendations[/bold]")
    console.print(f"  Budget: ${budget:.2f} in {stablecoin}\n")

    strategies = engine.generate_strategies(stablecoin_deposit=budget)
    triggers = engine.generate_trigger_recommendations(strategies)

    if not triggers:
        console.print("[yellow]No trigger recommendations available.[/yellow]")
        return

    trigger_table = Table(box=box.ROUNDED, title="🎯 Jupiter Trigger API - Recommended Orders")
    trigger_table.add_column("Token", style="cyan")
    trigger_table.add_column("Current Price", justify="right")
    trigger_table.add_column("Entry Trigger", justify="right")
    trigger_table.add_column("Take Profit", justify="right")
    trigger_table.add_column("Stop Loss", justify="right")
    trigger_table.add_column("Budget", justify="right")
    trigger_table.add_column("Confidence", justify="right")

    for t in triggers:
        trigger_table.add_row(
            t["symbol"],
            f"${t['current_price']:.4f}" if t['current_price'] < 1 else f"${t['current_price']:.2f}",
            f"[green]${t['entry_trigger_price']}[/green]",
            f"[yellow]${t['target_price']}[/yellow]",
            f"[red]${t['stop_loss_price']}[/red]",
            f"${t['allocated_budget_usd']:.2f}",
            t['confidence'],
        )

    console.print(trigger_table)

    # Show rationale for each
    console.print("\n[bold]Strategy Rationale:[/bold]")
    for t in triggers:
        console.print(f"  [cyan]{t['symbol']}[/cyan]: {t['rationale']}")

    console.print(f"\n[green]✓[/green] Generated {len(triggers)} trigger order recommendations.")


def cmd_dashboard(api_key: Optional[str] = None):
    """Display interactive dashboard."""
    print_header()

    client = JupiterClient(api_key)
    engine = StrategyEngine(client)

    console.print("[bold yellow]Dashboard mode: Fetching live data...[/bold yellow]\n")

    market = engine.analyze_market()
    strategies = engine.generate_strategies(stablecoin_deposit=1000)

    # Dashboard overview
    sentiment_map = {
        "bullish": "🟢 BULLISH",
        "slightly_bullish": "🟢↑ Bullish",
        "neutral": "⚪ NEUTRAL",
        "slightly_bearish": "🔴↓ Bearish",
        "bearish": "🔴 BEARISH",
    }
    sentiment_str = sentiment_map.get(market["sentiment"], "⚪ Unknown")

    best_pool = engine._find_best_stablecoin_pool()
    best_apy = best_pool["supply_apy"] if best_pool else 0

    dashboard = Panel(
        f"[bold]Market:[/bold] {sentiment_str}\n"
        f"[bold]Best Lend APY:[/bold] [green]{best_apy:.1f}%[/green]\n"
        f"[bold]Strategies:[/bold] {len(strategies)} active\n"
        f"[bold]Top Pick:[/bold] {strategies[0]['symbol'] if strategies else 'N/A'} "
        f"(Score: {strategies[0]['strategy_score']:.0f}/100)\n"
        f"[bold]Total Yield Budget:[/bold] ${sum(s['allocation_usd'] for s in strategies[:5]):.2f}\n"
        f"[bold]Mode:[/bold] {'API Key' if client.api_key else 'Keyless (0.5 RPS)'}",
        title="📊 Jupiter Resonance Dashboard",
        border_style="bold cyan",
    )
    console.print(dashboard)

    # Show top strategies
    console.print("[bold]\nTop Strategies:[/bold]")
    for i, s in enumerate(strategies[:3], 1):
        change = f"{s['change_24h']:+.1f}%" if s['change_24h'] else "N/A"
        console.print(
            f"  {i}. [cyan]{s['symbol']}[/cyan] @ ${s['price_usd']:.2f} "
            f"({change}) | Score: {s['strategy_score']:.0f}/100"
        )

    console.print(f"\n[green]✓ Dashboard loaded.[/green] Run [bold]python resonance.py analyze[/bold] for detailed analysis.")


def resolve_token(token_str: str) -> Optional[str]:
    """Resolve a token string to a mint address."""
    token_str = token_str.upper()
    if token_str in KNOWN_TOKEN_MINTS:
        return KNOWN_TOKEN_MINTS[token_str]
    # Check if it's already a mint
    if len(token_str) >= 32 and len(token_str) <= 44:
        return token_str
    return None
