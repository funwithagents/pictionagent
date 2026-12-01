"""The `pictionagent` command (specs/app.md).

For now it only loads the config file and says which sections are on; the controller and the page
replace this body in the page-and-app plan.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from pictionagent.config import SECTIONS, load_config


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="pictionagent", description="A draw-and-guess game hosted by a WICA agent."
    )
    # Required, with no default: the example configs are templates to copy and adapt.
    parser.add_argument("--config", required=True, help="Path to the config JSON file.")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(1) from exc
    on = ["wica", "game"]
    if config.asr is not None:
        on.append("asr")
    if config.body is not None:
        on.append(type(config.body).__name__.removesuffix("Config").lower())
    print(f"config loaded: {', '.join(on)} (of {', '.join(sorted(SECTIONS))})")


if __name__ == "__main__":
    main()
