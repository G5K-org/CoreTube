#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
"""Hide YouTube's "This device no longer fully supports YouTube" on the home page.

YouTube shows it to every device it does not know as a current one, and the
devices it does know only get protected streams (see TV_USER_AGENT in
default.py). So take the notice out of YouTube's answers, through Cobalt's
DevTools port, which listens on this device only. Runs beside Cobalt and ends
with it; if anything fails, the notice just stays.
"""

import base64
import json
import os
import socket
import struct
import sys
import time
import urllib.request

HOST, PORT = "127.0.0.1", 9222
START_TIMEOUT = 60

# The notice links to yt.be/device-upgrade in every language.
SCRIPT = """(() => {
  if (window.__coretubeHideNotice) return;
  window.__coretubeHideNotice = true;
  const parse = JSON.parse;
  const isNotice = (item) => item && item.alertWithActionsRenderer &&
      JSON.stringify(item.alertWithActionsRenderer).includes('device-upgrade');
  const clean = (node) => {
    if (!node || typeof node !== 'object') return;
    if (Array.isArray(node)) {
      for (let i = node.length - 1; i >= 0; i--) if (isNotice(node[i])) node.splice(i, 1);
    }
    for (const key in node) clean(node[key]);
  };
  JSON.parse = function(text) {
    const result = parse.apply(this, arguments);
    try {
      if (typeof text === 'string' && text.includes('device-upgrade')) clean(result);
    } catch (e) {}
    return result;
  };
})()"""


def youtube_page():
    """Path of the YouTube page's DevTools socket, once Cobalt has opened it."""
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"http://{HOST}:{PORT}/json", timeout=2) as r:
                for target in json.load(r):
                    url = target.get("url", "")
                    if url.startswith("https://www.youtube.com/"):
                        return "/devtools/page/" + target["id"]
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    return None


def text_frame(message):
    """A masked WebSocket text frame."""
    data = message.encode("utf-8")
    if len(data) < 126:
        head = struct.pack(">BB", 0x81, 0x80 | len(data))
    else:
        head = struct.pack(">BBH", 0x81, 0x80 | 126, len(data))
    mask = os.urandom(4)
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data))


def main():
    path = youtube_page()
    if path is None:
        print("hide notice: off (no page)", flush=True)
        return
    connection = socket.create_connection((HOST, PORT), 5)
    key = base64.b64encode(os.urandom(16)).decode()
    connection.sendall(
        (
            f"GET {path} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        ).encode()
    )
    if b" 101 " not in connection.recv(4096).split(b"\r\n", 1)[0]:
        print("hide notice: off (no DevTools connection)", flush=True)
        return
    # For pages loaded from now on, and for the one that is loading.
    calls = (
        ("Page.enable", {}),
        ("Page.addScriptToEvaluateOnNewDocument", {"source": SCRIPT}),
        ("Runtime.evaluate", {"expression": SCRIPT}),
    )
    for number, (method, params) in enumerate(calls, 1):
        call = {"id": number, "method": method, "params": params}
        connection.sendall(text_frame(json.dumps(call)))
    print("hide notice: on", flush=True)
    # The script for new pages lasts as long as the connection.
    connection.settimeout(None)
    while connection.recv(65536):
        pass


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        print(f"hide notice: ended ({error})", file=sys.stderr, flush=True)
