import argparse
import logging

from . import __version__


def main() -> None:
    p = argparse.ArgumentParser(prog="tosco-drops", description="Tosco Twitch Drops Mine")
    p.add_argument("--host", help="padrão 127.0.0.1 (ou o de settings.json)")
    p.add_argument("--port", type=int)
    p.add_argument("--no-browser", action="store_true", help="não abrir o navegador")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    from .app import run_server
    run_server(a.host, a.port, open_browser=not a.no_browser)


if __name__ == "__main__":
    main()
