"""Manual smoke tests for ps4_to_steam_core.py (run headlessly, no GUI)."""
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import ps4_to_steam_core as core
from PIL import Image
import piexif

TMP = Path("/tmp/ps4_test")
if TMP.exists():
    shutil.rmtree(TMP)
TMP.mkdir(parents=True)

SOURCE = TMP / "source"
SOURCE.mkdir()
STEAM = TMP / "Steam"
USER_ID = "12345678"
APP_ID = "268910"

failures = []


def check(label, cond):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {label}")
    if not cond:
        failures.append(label)


# ---------------------------------------------------------------- date parsing
cases = {
    "Screenshot_20220708155658.jpg": datetime(2022, 7, 8, 15, 56, 58),
    "Screenshot_20220708155658_1.jpg": datetime(2022, 7, 8, 15, 56, 58),  # old tool broke on this
    "IMG-20220708-WA0001.jpg": datetime(2022, 7, 8, 12, 0, 0),
    "20200101190533.jpg": datetime(2020, 1, 1, 19, 5, 33),
    "vacation photo.jpg": None,  # no date -> fallback used, just check it doesn't crash
}
for name, expected in cases.items():
    dt = core.extract_date_from_filename(name)
    if expected is not None:
        check(f"date parse '{name}' -> {dt}", dt == expected)
    else:
        check(f"date parse '{name}' falls back without crashing -> {dt}", isinstance(dt, datetime))

# ---------------------------------------------------------------- build fake screenshots
filenames = [
    "Screenshot_20220708155658.jpg",
    "Screenshot_20220709090000_1.jpg",
    "Screenshot_20220709090000_2.jpg",  # same date as previous -> tests counter increment
    "random_shot.png",  # no parseable date -> should still process, using fallback date
]
for i, name in enumerate(filenames):
    img = Image.new("RGB", (1920, 1080), color=(10 * i, 20, 30))
    img.save(SOURCE / name)

# ---------------------------------------------------------------- run conversion
log_lines = []
results = core.process_folder(
    source_folder=SOURCE,
    steam_path=STEAM,
    user_id=USER_ID,
    app_id=APP_ID,
    log=log_lines.append,
)
for line in log_lines:
    print("   ", line)

check("all 4 files processed", len(results) == 4)
check("all succeeded", all(r.ok for r in results))

screenshots_dir = core.build_screenshots_dir(STEAM, USER_ID, APP_ID)
thumbs_dir = screenshots_dir / "thumbnails"
out_files = sorted(p.name for p in screenshots_dir.glob("*.jpg"))
thumb_files = sorted(p.name for p in thumbs_dir.glob("*.jpg"))

check(f"4 full-size files created: {out_files}", len(out_files) == 4)
check(f"4 thumbnails created: {thumb_files}", len(thumb_files) == 4)
check("filenames match Steam format YYYY-MM-DD_#####.jpg", all(
    __import__("re").fullmatch(r"\d{4}-\d{2}-\d{2}_\d{5}\.jpg", n) for n in out_files
))

# two screenshots share 2022-07-09 -> counters must differ
same_day = sorted(n for n in out_files if n.startswith("2022-07-09"))
check(f"same-day files got distinct counters: {same_day}", len(same_day) == 2 and same_day[0] != same_day[1])

# thumbnail size check
sample_thumb = next(thumbs_dir.glob("*.jpg"))
with Image.open(sample_thumb) as im:
    check(f"thumbnail is exactly 200x112 for a 16:9 screenshot (got {im.size})", im.size == (200, 112))

# EXIF check
# The counter depends on sort order, which differs between OSes (Windows
# sorts case-insensitively), so look the file up by its date only.
matches = sorted(screenshots_dir.glob("2022-07-08_?????.jpg"))
check(f"exactly one output for the known date 2022-07-08 (got {[m.name for m in matches]})", len(matches) == 1)
sample_full = matches[0]
exif = piexif.load(str(sample_full))
dt_original = exif["Exif"].get(piexif.ExifIFD.DateTimeOriginal, b"").decode()
check(f"EXIF DateTimeOriginal set correctly (got {dt_original})", dt_original == "2022:07:08 15:56:58")

# filesystem mtime check
import os
mtime = os.path.getmtime(sample_full)
expected_ts = datetime(2022, 7, 8, 15, 56, 58).timestamp()
check("filesystem mtime matches parsed date", abs(mtime - expected_ts) < 2)

# ---------------------------------------------------------------- re-run: no overwrite
results2 = core.process_folder(
    source_folder=SOURCE,
    steam_path=STEAM,
    user_id=USER_ID,
    app_id=APP_ID,
    log=print,
)
out_files_after = sorted(p.name for p in screenshots_dir.glob("*.jpg"))
check(
    f"second run adds new files instead of overwriting (before={len(out_files)}, after={len(out_files_after)})",
    len(out_files_after) == len(out_files) + 4,
)

# ---------------------------------------------------------------- empty folder warning
empty_dir = TMP / "empty"
empty_dir.mkdir()
warn_log = []
empty_results = core.process_folder(empty_dir, STEAM, USER_ID, "999999", log=warn_log.append)
check("empty folder returns no results", empty_results == [])
check("empty folder logs a warning", any("WARNING" in l for l in warn_log))

print()
if failures:
    print(f"{len(failures)} CHECK(S) FAILED:")
    for f in failures:
        print(" -", f)
    sys.exit(1)
else:
    print("ALL CHECKS PASSED")
