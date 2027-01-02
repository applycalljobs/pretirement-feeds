#!/bin/bash
# Collect every employer's jobs again and update feeds/. Changes nothing if a check fails.
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
mkdir "$work/raw" "$work/feeds"
cp feeds/*.xml "$work/feeds/"

pids=()
for s in sci firststudent vail lowes paylocity compass jacksonhewitt comfortkeepers umich newsolutions delawarenorth davidsbridal wegmans colorado addus governmentjobs kempersports erickson workday crackerbarrel michaels nationalexpress brightstar bayada careerplug truist pnc redsox kelly elara enterprise brightspring; do
    python3 -I collect.py "$s" "$work/raw" 2> "$work/$s.log" &
    pids+=($!)
done
for p in "${pids[@]}"; do wait "$p" || { cat "$work"/*.log; exit 1; }; done

python3 -I build.py "$work/raw" "$work/feeds" "$(date +%F)" > /dev/null
python3 -I check.py "$work/feeds" | tee "$work/check.txt"
grep -q "^problems 0 " "$work/check.txt"
[ "${1:-}" = "--allow-drop" ] || python3 -I drop.py feeds "$work/feeds"
cp "$work"/feeds/*.xml feeds/
python3 -I quiz/build_jobs.py feeds quiz/jobs.json "$(date +%F)"

# Pay options the site still needs (create them there, then add the names to salary_terms.txt)
python3 -I tag_pay.py
