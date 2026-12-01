"""Prepare or review nutrition proposals from the backend operator's terminal."""

import argparse
import json
import os

import requests

from app import app
from assistant import llm_provider
from llm_common import ProviderError
from nutrition_review import ReviewConflict, decide_estimate, next_dishes, pending_reviews, prepare_dish


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare", help="Look up nutrition for up to eight dishes")
    commands.add_parser("pending", help="List pending nutrition proposals")
    review = commands.add_parser("review", help="Record a human review decision")
    review.add_argument("dish_id", type=int)
    review.add_argument("decision", choices=("approved", "rejected"))
    args = parser.parse_args()

    with app.app_context():
        try:
            if args.command == "prepare":
                provider, key = llm_provider()
                usda_key = os.environ.get("USDA_API_KEY", "").strip() or "DEMO_KEY"
                with requests.Session() as client:
                    for dish in next_dishes():
                        state = prepare_dish(dish, usda_key, provider.web_estimate, key, client)
                        print(f"{dish.id} {dish.name}: {state}", flush=True)
            elif args.command == "pending":
                print(json.dumps(pending_reviews(), indent=2))
            else:
                decide_estimate(args.dish_id, args.decision)
                print(f"Dish {args.dish_id}: {args.decision}")
        except (ProviderError, ReviewConflict) as exc:
            raise SystemExit(str(exc)) from None
        except requests.RequestException:
            raise SystemExit("USDA lookup failed. Any results saved before the error are still available.") from None


if __name__ == "__main__":
    main()
