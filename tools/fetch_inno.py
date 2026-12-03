import sys, time, urllib.request, pathlib

url = "https://files.jrsoftware.org/is/6/innosetup-6.4.3.exe"
dest = pathlib.Path(r"F:\doitvision-website\_tmpwork\innosetup.exe")
for attempt in range(4):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as fh:
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                fh.write(chunk)
        size = dest.stat().st_size
        print("OK", size)
        sys.exit(0 if size > 3_000_000 else 1)
    except Exception as exc:
        print("attempt", attempt, "failed:", exc)
        time.sleep(1.5)
sys.exit(1)
