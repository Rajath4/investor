import argparse
import json
from .db import Session, migrate
from .service import review
from .research import research
from .backtesting import backtest
from .market import ingest


def main():
    parser = argparse.ArgumentParser(description="Maximum Delta local operations")
    parser.add_argument(
        "command", choices=["migrate", "review", "research", "backtest", "import", "doctor"]
    )
    parser.add_argument("--symbol")
    parser.add_argument("--file")
    parser.add_argument("--start")
    parser.add_argument("--end")
    args = parser.parse_args()
    migrate()
    with Session() as session:
        if args.command == "migrate":
            result = {"schema": "ready"}
        elif args.command == "doctor":
            from .service import dashboard
            result = dashboard(session)["health"]["readiness"]
        elif args.command == "review":
            result = review(session)
        elif args.command == "research":
            if not args.symbol:
                parser.error("--symbol is required")
            result = research(session, args.symbol)
        elif args.command == "backtest":
            if not args.start or not args.end:
                parser.error(
                    "--start and --end (timezone-aware ISO timestamps) are required"
                )
            result = backtest(session, args.start, args.end)
        else:
            if not args.file:
                parser.error("--file is required")
            with open(args.file) as source:
                rows = json.load(source)
            result = ingest(session, rows["rows"] if isinstance(rows, dict) else rows)
        session.commit()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
