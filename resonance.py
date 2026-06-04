#!/home/hermes/venv/evo/bin/python3
"""
Jupiter Resonance - Yield-Aware Strategy Analyzer for Jupiter's DeFi APIs

A creative integration of Jupiter's Price V3, Tokens V2, Lend Earn,
and Trigger APIs for the "Not Your Regular Bounty" on Superteam Earn.

Usage:
    python resonance.py analyze [--token TOKEN] [--deposit AMOUNT] [--risk PROFILE]
    python resonance.py sniper [--min-drop PCT] [--max-volatility PCT]
    python resonance.py triggers [--budget AMOUNT] [--stablecoin SYMBOL]
    python resonance.py dashboard
    python resonance.py --help
"""

import sys
import os
import argparse
import logging

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

# Disable noisy loggers
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("requests").setLevel(logging.WARNING)
logging.getLogger("resonance").setLevel(logging.WARNING)


def main():
    parser = argparse.ArgumentParser(
        description="Jupiter Resonance - Yield-Aware Strategy Analyzer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python resonance.py analyze
  python resonance.py analyze --token SOL --deposit 5000 --risk aggressive
  python resonance.py sniper --min-drop 10
  python resonance.py triggers --budget 2000
  python resonance.py dashboard

Set JUPITER_API_KEY env var for higher rate limits:
  export JUPITER_API_KEY="your-key-here"
        """,
    )

    parser.add_argument(
        "--api-key",
        help="Jupiter API key (or set JUPITER_API_KEY env var)",
        default=None,
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Analyze command
    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Analyze market and generate YEDCA strategies",
    )
    analyze_parser.add_argument(
        "--token", "-t",
        help="Target token symbol (e.g., SOL, JUP, BONK)",
        default=None,
    )
    analyze_parser.add_argument(
        "--deposit", "-d",
        type=float,
        default=1000.0,
        help="Stablecoin deposit amount for yield calculation (default: $1000)",
    )
    analyze_parser.add_argument(
        "--risk", "-r",
        choices=["conservative", "moderate", "aggressive", "degen"],
        default="moderate",
        help="Risk profile (default: moderate)",
    )

    # Sniper command
    sniper_parser = subparsers.add_parser(
        "sniper",
        help="Scan for discounted entry opportunities",
    )
    sniper_parser.add_argument(
        "--min-drop",
        type=float,
        default=5.0,
        help="Minimum 24h price drop percentage (default: 5%)",
    )
    sniper_parser.add_argument(
        "--max-volatility",
        type=float,
        default=0.5,
        help="Maximum acceptable volatility (default: 0.5)",
    )
    sniper_parser.add_argument(
        "--deposit", "-d",
        type=float,
        default=1000.0,
        help="Budget for analysis",
    )

    # Triggers command
    triggers_parser = subparsers.add_parser(
        "triggers",
        help="Generate Trigger API order recommendations",
    )
    triggers_parser.add_argument(
        "--budget", "-b",
        type=float,
        default=1000.0,
        help="Budget for trigger orders",
    )
    triggers_parser.add_argument(
        "--stablecoin", "-s",
        default="USDC",
        help="Stablecoin to use (default: USDC)",
    )

    # Dashboard command
    subparsers.add_parser(
        "dashboard",
        help="Display live dashboard",
    )

    args = parser.parse_args()

    if args.debug:
        logging.getLogger("resonance").setLevel(logging.DEBUG)

    api_key = args.api_key or os.environ.get("JUPITER_API_KEY")

    # Import CLI module (lazy import for faster startup)
    from src.cli import (
        cmd_analyze,
        cmd_sniper,
        cmd_triggers,
        cmd_dashboard,
    )

    if args.command == "analyze":
        cmd_analyze(
            api_key=api_key,
            target_token=args.token,
            deposit=args.deposit,
            risk=args.risk,
        )
    elif args.command == "sniper":
        cmd_sniper(
            api_key=api_key,
            min_drop=args.min_drop,
            max_volatility=args.max_volatility,
            deposit=args.deposit,
        )
    elif args.command == "triggers":
        cmd_triggers(
            api_key=api_key,
            budget=args.budget,
            stablecoin=args.stablecoin,
        )
    elif args.command == "dashboard":
        cmd_dashboard(api_key=api_key)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
