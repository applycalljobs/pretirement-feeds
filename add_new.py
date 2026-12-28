"""Add jobs from a separate build to feeds/ without collecting every employer again.

Usage: python3 -I add_new.py <folder built by build.py>
Used when a new employer is added between refreshes. Jobs whose id is already listed are left alone.
"""
import re
import sys
import glob
import os

for path in sorted(glob.glob(f"{sys.argv[1]}/*.xml")):
    target = f"feeds/{os.path.basename(path)}"
    with open(path, encoding="utf-8") as f:
        new = re.findall(r"<job>.*?</job>\n", f.read(), re.S)
    with open(target, encoding="utf-8") as f:
        text = f.read()
    listed = set(re.findall(r"<job><id>([^<]+)</id>", text))
    fresh = [j for j in new if re.match(r"<job><id>([^<]+)</id>", j).group(1) not in listed]
    if fresh:
        with open(target, "w", encoding="utf-8") as f:
            f.write(text.replace("</jobs>", "".join(fresh) + "</jobs>"))
    print(target, "added", len(fresh))
