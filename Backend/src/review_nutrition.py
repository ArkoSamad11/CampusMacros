"""Prepare or review nutrition proposals from the backend operator's terminal."""

import argparse
import json
import os
from pathlib import Path
import sys
from time import sleep

import requests

from app import app
from nutrition_review import (
    ReviewConflict, confirm_references, decide_estimate, next_dishes, pending_reviews, prepare_dish,
)


def prepare_batch(limit=8):
    usda_key = os.environ.get("USDA_API_KEY", "").strip() or "DEMO_KEY"
    with requests.Session() as client:
        for dish in next_dishes(limit, usda_only=True):
            state = prepare_dish(dish, usda_key, None, None, client)
            print(f"{dish.id} {dish.name}: {state}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare", help="Cache USDA matches")
    prepare.add_argument("--limit", type=int, default=8)
    prepare.add_argument("--watch", type=int, metavar="MINUTES")
    prepare.add_argument("--usda-only", action="store_true", help=argparse.SUPPRESS)
    confirm = commands.add_parser("confirm", help="Cache estimates from pairs of researched references")
    confirm.add_argument("references", type=Path)
    commands.add_parser("pending", help="List pending nutrition proposals")
    review = commands.add_parser("review", help="Record a human review decision")
    review.add_argument("dish_id", type=int)
    review.add_argument("decision", choices=("approved", "rejected"))
    args = parser.parse_args()

    if args.command == "prepare":
        if not 1 <= args.limit <= 100 or (args.watch is not None and not 1 <= args.watch <= 60):
            parser.error("Use a limit from 1 to 100 and a watch interval from 1 to 60 minutes.")
        while True:
            with app.app_context():
                try:
                    prepare_batch(args.limit)
                except requests.RequestException:
                    if args.watch is None:
                        raise SystemExit("USDA lookup paused. Previously cached results were retained.") from None
                    print("Nutrition preparation paused. The worker will retry.", file=sys.stderr, flush=True)
            if args.watch is None:
                return
            sleep(args.watch * 60)

    with app.app_context():
        try:
            if args.command == "pending":
                print(json.dumps(pending_reviews(), indent=2))
            elif args.command == "confirm":
                print(json.dumps(confirm_references(json.loads(args.references.read_text())), indent=2))
            else:
                decide_estimate(args.dish_id, args.decision)
                print(f"Dish {args.dish_id}: {args.decision}")
        except (OSError, KeyError, TypeError, ValueError, ReviewConflict) as exc:
            raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
