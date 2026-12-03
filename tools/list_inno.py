import urllib.request, re, sys
for url in ("https://files.jrsoftware.org/is/6/", "https://files.jrsoftware.org/is/5/"):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
        names = re.findall(r'href="([^"]+\.exe)"', html)
        print(url, "->", names[-12:])
    except Exception as exc:
        print(url, "FAIL", exc)
