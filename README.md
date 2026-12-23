# pretirement.jobs feeds

One XML feed per idea, in `feeds/`, for the pretirement.jobs Job Importer. Each job comes from the employer's own career site and links back to it.

Rebuild (needs Python 3.10 or later, nothing to install):

    mkdir -p raw feeds
    for s in sci firststudent vail lowes paylocity addus compass jacksonhewitt comfortkeepers umich newsolutions delawarenorth; do python3 -I collect.py $s raw; done
    python3 -I build.py raw feeds $(date +%F)
    python3 -I check.py feeds --links

`collect.py` follows each site's robots.txt. A site that asks automated visitors to stay away, or shows a robot check, is left out.
