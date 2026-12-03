import sys, urllib.request, pathlib

urls = [
    "https://sourceforge.net/projects/nsis/files/NSIS%203/3.10/nsis-3.10.zip/download",
    "https://downloads.sourceforge.net/project/nsis/NSIS%203/3.10/nsis-3.10.zip",
    "https://nsis.sourceforge.io/download/3.10/nsis-3.10.zip",
]
dest = pathlib.Path(r"F:\doitvision-website\_tmpwork\nsis.zip")
dest.parent.mkdir(parents=True, exist_ok=True)
for url in urls:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as fh:
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                fh.write(chunk)
        print("OK", url, dest.stat().st_size)
        sys.exit(0)
    except Exception as exc:
        print("FAIL", url, exc)
sys.exit(1)
