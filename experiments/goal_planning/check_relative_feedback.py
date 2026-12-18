"""Evaluate a saved relative-placement receipt and observation sequence."""
import argparse
import json
from pathlib import Path
from integration.experimental.relative_feedback import verify_relative


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record",type=Path)
    args=parser.parse_args()
    data=json.loads(args.record.read_bytes())
    result=verify_relative(data["goal"],data["before"],data["after"],data["settled"],
                           data["receipt"],**data["tolerances"])
    print(json.dumps(result,ensure_ascii=False))
    return 0 if result["status"]=="verified" else 1


if __name__=="__main__":
    raise SystemExit(main())
