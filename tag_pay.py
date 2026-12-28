"""Refresh the salary_ready tag in feeds/ after adding names to salary_terms.txt. Usage: python3 tag_pay.py
Then lists the pay options the site still lacks, most used first."""
import collections
import glob
import html
import os
import re

here = os.path.dirname(os.path.abspath(__file__))
with open(f"{here}/salary_terms.txt", encoding="utf-8") as f:
    terms = {line.strip() for line in f if line.strip()}
missing = collections.Counter()


def tag(m):
    name = html.unescape(m.group(1))
    if name and name not in terms:
        missing[name] += 1
    return f"<salary_range>{m.group(1)}</salary_range><salary_ready>{'1' if name in terms else ''}</salary_ready>"


for path in glob.glob(f"{here}/feeds/*.xml"):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r"<salary_range>([^<]*)</salary_range>(?:<salary_ready>[^<]*</salary_ready>)?", tag, text)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
print(f"{sum(missing.values())} jobs wait for {len(missing)} missing options")
for name, n in missing.most_common():
    print(n, name)
