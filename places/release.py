"""Which edition of Overture Maps to read: the newest in their own store. They keep about two and take the older ones away, so a named one stops
existing after some weeks (2026-12-26: the job was pinned to October's, gone by then, and 37 cities in a row failed). The store's own list is asked, never
stac.overturemaps.org, which answers 429 to GitHub's runners."""
import re
import urllib.request

LIST = "https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/"


def newest(listing):
    """The newest edition a store's list names, or "" when it names none."""
    return max(re.findall(r"<Prefix>release/(\d{4}-\d{2}-\d{2}\.\d+)/</Prefix>", listing), default="")


def ask():
    req = urllib.request.Request(LIST, headers={"User-Agent": "OuterView places job"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return newest(r.read().decode())


def after_failure(prev, today):
    """What the index says of a city that could not be read: a city we hold keeps its line as it is; one we never had is counted, to be tried again."""
    if prev and prev.get("n", 0) > 0 and not prev.get("fail"):
        return dict(prev)
    return {"n": 0, "updated": today, "fail": 1, "attempts": int((prev or {}).get("attempts", 0)) + 1}
