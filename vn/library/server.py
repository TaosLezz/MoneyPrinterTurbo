"""Start the scanner even before the first browser connects."""

import logging
import sys

from streamlit.web import cli

from .worker import shared


def main():
    library = None
    if "--server.address=127.0.0.1" in sys.argv:
        try:
            library = shared()
        except Exception:
            logging.exception("Library unavailable")
    try:
        return cli.main()
    finally:
        if library:
            library.stop()


if __name__ == "__main__":
    sys.exit(main())
