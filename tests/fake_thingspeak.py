"""
A stand-in for ThingSpeak, for tests and for practising without the ESP32.
It is NOT real data: never use it for results or for the demonstration video.

    python tests/fake_thingspeak.py [normal|lid|offline|invalid]

Then, in another terminal, start the website against it:

    THINGSPEAK_URL=http://127.0.0.1:8099 SMARTBIN_CHANNEL_ID=1 SMARTBIN_READ_KEY=x python run.py
"""

import json
import math
import sys
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

EMPTY_CM, FULL_CM = 26.5, 4.0       # as in the Arduino sketch
CYCLE = 60                          # messages from empty to emptied again


def feeds(scenario="normal", now=None, count=200):
    """Records like those of the board, one every 20 seconds."""
    now = now or datetime.now(timezone.utc)
    if scenario == "offline":
        now -= timedelta(minutes=12)
    first = int(now.timestamp()) // 20 - count + 1
    out = []
    for n in range(first, first + count):
        step = n % CYCLE
        fill = min(100, 6 + step * 1.55 + 1.2 * math.sin(n * 1.7))
        record = {"created_at": datetime.fromtimestamp(n * 20, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "entry_id": n, "field1": f"{EMPTY_CM - fill / 100 * (EMPTY_CM - FULL_CM):.2f}",
                  "field2": f"{fill:.2f}", "field3": "1", "field4": "5",
                  "field5": str(int(fill >= 90)), "field6": "-58", "field7": None}
        last = n > first + count - 7
        if scenario == "lid" and last:
            record.update(field1=None, field2=None, field3=None, field4=None, field5=None, field7="1")
        if scenario == "invalid" and last:
            record.update(field1=None, field2=None, field3="0", field4="1", field5=None)
        out.append(record)
    return out


def serve(scenario="normal", port=8099):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"channel": {"id": 1}, "feeds": feeds(scenario)}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return HTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    kind = sys.argv[1] if len(sys.argv) > 1 else "normal"
    print(f"Fake ThingSpeak ({kind}) on http://127.0.0.1:8099, stop with Ctrl+C")
    serve(kind).serve_forever()
