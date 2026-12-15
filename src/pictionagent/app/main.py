"""The `pictionagent` command (specs/app.md).

``pictionagent --config FILE`` loads the config, builds the controller (the body is entered here),
builds the page, starts the session, serves the page until the process is asked to stop, and closes
the controller whatever happened after the build. A config file that cannot be loaded still opens
the page, with the reason on its banner.
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable, Sequence
from typing import Any

from pictionagent.app.config import PictionagentConfig
from pictionagent.app.controller import GameController

logger = logging.getLogger(__name__)

# Builds the page over a controller; returns something with a ``launch(**kwargs)``. A seam so the
# tests can run the lifecycle with no server.
PageBuilder = Callable[[GameController], Any]


def _default_page(controller: GameController) -> Any:
    from pictionagent.app.page import build_page

    return build_page(controller)


def open_controller(path: str) -> GameController:
    """The controller for the config at *path*, or a degraded one carrying why it cannot load."""
    try:
        config = PictionagentConfig.from_json_file(path)
    except ValueError as exc:
        logger.warning("the config could not be loaded: %s", exc)
        return GameController.degraded(str(exc))
    return GameController(config)


def main(
    argv: Sequence[str] | None = None,
    *,
    open_session: Callable[[str], GameController] = open_controller,
    page: PageBuilder = _default_page,
) -> None:
    parser = argparse.ArgumentParser(
        prog="pictionagent", description="A draw-and-guess game hosted by a WICA agent."
    )
    # Required, with no default: the example configs are templates to copy and adapt.
    parser.add_argument("--config", required=True, help="Path to the config JSON file.")
    parser.add_argument("--host", default="127.0.0.1", help="The address to serve on.")
    parser.add_argument("--port", type=int, default=None, help="The port to serve on.")
    args = parser.parse_args(argv)

    # An entry point sets the process's logging; the package configures none on import.
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger("wica").setLevel(logging.INFO)
    logging.getLogger("pictionagent").setLevel(logging.INFO)

    controller = open_session(args.config)
    # The body is entered by now: whatever fails from here on must still release it.
    try:
        built = page(controller)
        controller.start()
        built.launch(server_name=args.host, server_port=args.port)
    finally:
        controller.close()


if __name__ == "__main__":
    main()
