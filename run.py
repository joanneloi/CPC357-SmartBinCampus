"""Start the SmartBin Malaysia website."""

import argparse
import socket

from SmartBin_Web import live, storage, watcher
from SmartBin_Web.engine import start
from SmartBin_Web.server import create_app


def lan_address():
    """This computer's address on the local Wi-Fi. Nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--phone", action="store_true",
                        help="let phones on the same Wi-Fi open the website")
    args = parser.parse_args()

    engine = start()
    app = create_app(engine)
    watcher.start(engine)
    print(f"\n  SmartBin Malaysia   http://127.0.0.1:{args.port}")
    if args.phone:
        print(f"  On your phone       http://{lan_address()}:{args.port}")
    print("  BIN001              " + ("connected to ThingSpeak" if live.configured() else
                                      "not connected, see README.md step 3"))
    if not storage.users():
        print("  First visit         create the manager account on this computer")
    print("  Stop                Ctrl+C\n")
    app.run(host="0.0.0.0" if args.phone else "127.0.0.1", port=args.port, threaded=True)


if __name__ == "__main__":
    main()
