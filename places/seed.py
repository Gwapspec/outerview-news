"""Seeds the next N cities from queue.json: streams each city's Overture places through overture.py, writes
data/<cc>_<name>.jsonl and data/index.json ({cityId: {"n": rows, "updated": day}}). Skips cities already in the index.
usage: python3 -I places/seed.py 40"""
import json
import math
import os
import subprocess
import sys
import time

N = int(sys.argv[1]) if len(sys.argv) > 1 else 40
MINUTES = float(os.environ.get("SEED_MINUTES", "40"))  # stop in time for the commit; the job has a hard timeout
START = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import release  # noqa: E402  (beside this file)

queue = json.load(open(os.path.join(HERE, "queue.json")))
idx_path = os.path.join(HERE, "data", "index.json")
index = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
today = time.strftime("%Y-%m-%d")


def eligible(c):
    e = index.get(c["id"])
    if e is None:
        return True
    if not e.get("fail"):
        return False
    if "attempts" not in e:
        return True  # failed under the first job, which had no retries: try again now
    return e["attempts"] < 6 and e["updated"] < today  # one more try a day, up to six


# The thin first cities, read again (again.json; world-view docs/THIN-CITIES.md): each once for the list's day, first.
again_path = os.path.join(HERE, "again.json")
AGAIN = json.load(open(again_path)) if os.path.exists(again_path) else {"day": "", "cities": []}
redo = [c for c in AGAIN["cities"] if (index.get(c["id"]) or {}).get("again") != AGAIN["day"]][:N]
# Shared places: a city whose file is current is only marked, so the site lists the places it shares with a neighbour.
marked = 0
for cid in AGAIN.get("share", []):
    e = index.get(cid)
    if e and e.get("n", 0) > 0 and not e.get("fail") and e.get("again") != AGAIN["day"]:
        e["again"] = AGAIN["day"]
        marked += 1
if marked:
    json.dump(index, open(idx_path, "w"), sort_keys=True)
    print(f"{marked} cities marked to share their neighbours' places", flush=True)
todo = redo + [c for c in queue if eligible(c)][: max(0, N - len(redo))]
print(f"{len(index)} in the index, {len(todo)} this run ({len(redo)} read again), {sum(1 for c in queue if eligible(c))} eligible", flush=True)


def fetch(c, bbox, out):
    """Streams one city through the filter (download.py, release pinned); three tries with backoff (S3 answers 503 now and then)."""
    err_path = out + ".err"
    for attempt in range(3):
        with open(err_path, "w") as errf:
            dl = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "download.py"), f"--bbox={bbox}", "-f", "geojsonseq", "--type=place"], stdout=subprocess.PIPE, stderr=errf)
            with open(out + ".tmp", "w") as f:
                flt = subprocess.run([sys.executable, "-I", os.path.join(HERE, "overture.py"), c["id"], str(c["lat"]), str(c["lng"])], stdin=dl.stdout, stdout=f, stderr=subprocess.PIPE, text=True)
            dl.wait()
        err = open(err_path, errors="replace").read().strip()[-240:]
        os.remove(err_path)
        if dl.returncode == 0 and flt.returncode == 0:
            return True, ""
        print(f"RETRY {c['id']} try {attempt + 1} dl={dl.returncode} filter={flt.returncode} {err} {flt.stderr[-120:].strip()}", flush=True)
        time.sleep(5 * (3 ** attempt))
    return False, err


if todo:
    try:
        os.environ["OVERTURE_RELEASE"] = release.ask()
    except Exception as e:
        sys.exit(f"Overture's store did not say which editions it has ({e}): nothing read, nothing changed")
    if not os.environ["OVERTURE_RELEASE"]:
        sys.exit("Overture's store names no edition: nothing read, nothing changed")
    print(f"overture {os.environ['OVERTURE_RELEASE']}", flush=True)

lost = 0  # failures in a row: three, and it is the source, not the city
for c in todo:
    if lost >= 3:
        sys.exit("three cities in a row could not be read: stopped, the rest waits for the next run")
    if time.time() - START > MINUTES * 60:
        print(f"time budget of {MINUTES:.0f} min spent, the rest waits for the next run", flush=True)
        break
    pop = c.get("population") or 0
    r = 0.10 if pop < 1_000_000 else 0.16 if pop < 5_000_000 else 0.24
    k = r / max(0.2, math.cos(math.radians(c["lat"])))
    bbox = f"{c['lng'] - k:.3f},{c['lat'] - r:.3f},{c['lng'] + k:.3f},{c['lat'] + r:.3f}"
    out = os.path.join(HERE, "data", c["id"].replace("/", "_", 1) + ".jsonl")
    t0 = time.time()
    ok, err = fetch(c, bbox, out)
    if not ok and "429" in err:
        print(f"THROTTLED {c['id']}, left for the next run", flush=True)
        if os.path.exists(out + ".tmp"):
            os.remove(out + ".tmp")
        time.sleep(60)
        continue
    if not ok:
        prev = index.get(c["id"]) or {}
        print(f"FAIL {c['id']} {err}", flush=True)
        if os.path.exists(out + ".tmp"):
            os.remove(out + ".tmp")
        index[c["id"]] = release.after_failure(prev, today)  # a city we hold keeps its line
        json.dump(index, open(idx_path, "w"), sort_keys=True)
        lost += 1
        continue
    lost = 0
    os.replace(out + ".tmp", out)
    n = sum(1 for _ in open(out))
    index[c["id"]] = {"n": n, "updated": today, **({"again": AGAIN["day"]} if c in redo else {})}
    json.dump(index, open(idx_path, "w"), sort_keys=True)
    print(f"{c['id']} {n} rows {time.time() - t0:.0f}s", flush=True)
print("done", flush=True)
