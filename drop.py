"""Stop a refresh that loses too many jobs. Usage: python3 -I drop.py <current feeds> <new feeds>"""
import collections
import glob
import sys
import xml.etree.ElementTree as ET


def count(folder):
    return collections.Counter(c.text for p in glob.glob(folder + "/*.xml") for c in ET.parse(p).getroot().iterfind("jobs/job/company"))


old, new = count(sys.argv[1]), count(sys.argv[2])
lost = [f"{c}: {n} to {new[c]}" for c, n in old.items() if n >= 10 and new[c] < n * 0.6]
print("employers", dict(new))
if lost:
    sys.exit("Too many jobs lost, feeds not changed: " + "; ".join(lost))
