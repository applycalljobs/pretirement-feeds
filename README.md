# pretirement.jobs feeds

One XML feed per idea, in `feeds/`, for the pretirement.jobs Job Importer. Each job comes from the employer's own career site and links back to it.

Refresh (needs Python 3.10 or later, nothing to install; takes about 10 minutes):

    ./refresh.sh

It collects the jobs again, drops the ones that have closed, keeps the ones still open and adds new ones. It leaves `feeds/` alone if a check fails or an employer's jobs fall by more than 40%, because that usually means a career site was down. If the fall is real, run `./refresh.sh --allow-drop`.

`collect.py` follows each site's robots.txt. A site that asks automated visitors to stay away, or shows a robot check, is left out.

## Quiz

`quiz/` is the job-matching quiz for pretirement.jobs: a page with no build step. `match.js` holds the questions and the matching, `index.html` the page, and `jobs.json` the job list, which `refresh.sh` rebuilds from the feeds. Answers go to the Google Form set in `FORM` in `index.html`; while that is empty, nothing is saved and the results page shows what would be.
