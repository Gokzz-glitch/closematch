"""CLI: python -m closematch {serve,eval,fixtures,bench}"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="closematch")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="run the local web app")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--demo", action="store_true", help="load the synthetic demo day on start")
    e = sub.add_parser("eval", help="baseline vs CloseMatch on 30 labeled cases")
    e.add_argument("--seed", type=int, default=None, help="default: held-out seed")
    e.add_argument("--out", type=Path, default=None, help="write <out>.md and <out>.json")
    e.add_argument("--no-ocr", action="store_true", help="skip the raw-OCR pass (no Tesseract needed)")
    f = sub.add_parser("fixtures", help="write synthetic cases and the demo day to disk")
    f.add_argument("--out", type=Path, default=Path("data/fixtures"))
    b = sub.add_parser("bench", help="time OCR and matching on this machine")
    b.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)

    if args.cmd == "serve":
        import uvicorn

        from .web import create_app

        app = create_app()
        if args.demo:
            from fastapi.testclient import TestClient

            TestClient(app).post("/demo")
        print(f"CloseMatch on http://{'localhost' if args.host in ('0.0.0.0', '127.0.0.1') else args.host}:{args.port}")
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    elif args.cmd == "eval":
        from .evaluate import main as eval_main
        from .fixtures import HELDOUT_SEED

        eval_main(args.seed if args.seed is not None else HELDOUT_SEED, args.out, use_ocr=not args.no_ocr)
    elif args.cmd == "fixtures":
        from .fixtures import DEV_SEED, HELDOUT_SEED, demo_day, write_cases

        write_cases(DEV_SEED, args.out / "dev")
        write_cases(HELDOUT_SEED, args.out / "heldout")
        demo_day(args.out / "demo")
        print(f"wrote fixtures to {args.out}")
    elif args.cmd == "bench":
        from .bench import run_bench

        r = run_bench()
        print(json.dumps(r, indent=2))
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(r, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
