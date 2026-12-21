"""A small stand-in for the map server that reads our queries the way the real one does.

Backslashes in a quoted string are eaten once, patterns are plain extended ones (no ``\\s``, no
``(?:...)``), and ``make`` returns one element with the found values joined by semicolons. The old
pattern for "Oak Street" failed on exactly the first point while a mock that ignored the query
said everything was fine.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs

import httpx

_STRING = r'"((?:\\.|[^"\\])*)"'


def _unquote(s: str) -> str:
    return re.sub(r"\\(.)", r"\1", s)


def _pattern(s: str) -> re.Pattern[str]:
    s = _unquote(s)
    assert "(?" not in s and "\\" not in s, "the map server has no such pattern"
    return re.compile(s, re.IGNORECASE)


class FakeOverpass:
    def __init__(self, things: list[dict[str, str]], *, remark: str = "", status: int = 200):
        self.things = things  # tags of everything near the user
        self.remark, self.status = remark, status
        self.queries: list[str] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        ql = parse_qs(req.content.decode())["data"][0]
        self.queries.append(ql)
        if self.status != 200:
            return httpx.Response(self.status)
        if self.remark:
            return httpx.Response(200, json={"elements": [], "remark": self.remark})
        elements, found = [], []
        for part in re.findall(r'(?:"(?:\\.|[^"\\])*"|[^;"])+', ql):
            if part.startswith(("nwr", "way")):
                found = [t for t in self.things if self._selected(part, t)]
            elif made := re.match(r"make (\w+) (.*)", part):
                tags = {}
                for out, key in re.findall(rf"(\w+)=set\(t\[{_STRING}\]\)", made[2]):
                    tags[out] = ";".join(sorted({t[key] for t in found if key in t}))
                elements.append({"type": made[1], "id": 1, "tags": tags})
        return httpx.Response(200, json={"elements": elements})

    @staticmethod
    def _selected(part: str, tags: dict[str, str]) -> bool:
        if part.startswith("way") and "highway" not in tags:
            return False
        for filt in re.findall(r'\[((?:"(?:\\.|[^"\\])*"|[^\]"])*)\]', part.split("(around")[0]):
            strings = re.findall(_STRING, filt)
            if filt.startswith("~"):
                keys, values = _pattern(strings[0]), _pattern(strings[1])
                if not any(keys.search(k) and values.search(v) for k, v in tags.items()):
                    return False
            elif "~" in filt:
                if strings[0] not in tags or not _pattern(strings[1]).search(tags[strings[0]]):
                    return False
            elif strings[0] not in tags:
                return False
        return True
