"""The desktop's phone page (INDEX_HTML of plugins/add-ons/server_mode.py) with one script before its own and one after.

The page itself is not copied or edited. The result holds the access token, so it is handed straight to the WebView by
MainActivity and never served over the local port, where another app could ask for it.
"""
import json
from pathlib import Path


def build(index_html, token, actor):
    here = Path(__file__).parent
    before = (here / "before.js").read_text(encoding="utf-8")
    after = (here / "after.js").read_text(encoding="utf-8")
    css = (here / "phone.css").read_text(encoding="utf-8")
    head = f"<style>{css}</style><script>window.TK_PHONE={json.dumps({'token': token, 'actor': actor})};\n{before}</script></head>"
    tail = f"<script>{after}</script></body>"
    for mark in ("</head>", "</body>"):
        if index_html.count(mark) != 1:
            raise RuntimeError(f"The Toolkit's phone page changed: {mark} is not there exactly once")
    return index_html.replace("</head>", head).replace("</body>", tail)
