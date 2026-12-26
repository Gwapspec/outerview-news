"""python3 -I places/test_release.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import release  # noqa: E402

TWO = "<ListBucketResult><CommonPrefixes><Prefix>release/2026-11-18.0/</Prefix></CommonPrefixes><CommonPrefixes><Prefix>release/2026-12-16.0/</Prefix></CommonPrefixes></ListBucketResult>"
assert release.newest(TWO) == "2026-12-16.0"
assert release.newest(TWO.replace("2026-12-16.0", "2026-12-16.1")) == "2026-12-16.1"
assert release.newest("<html>503 Slow Down</html>") == ""
held = {"n": 440, "updated": "2026-11-08"}
assert release.after_failure(held, "2026-12-26") == held  # the fault of 2026-12-26: a failed second read said "0 places"
assert release.after_failure(None, "2026-12-26") == {"n": 0, "updated": "2026-12-26", "fail": 1, "attempts": 1}
assert release.after_failure({"n": 0, "fail": 1, "attempts": 2, "updated": "2026-12-25"}, "2026-12-26")["attempts"] == 3
print("release: 6 checks ok")
