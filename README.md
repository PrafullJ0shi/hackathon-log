<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.png">
  <img src="assets/banner-light.png" alt="Hackathon Log: a public ledger of entries, deadlines, follow-ups and results." width="100%">
</picture>

<p align="center">
  <a href="https://github.com/PrafullJ0shi/hackathon-log/actions/workflows/pages.yml"><img alt="Build and deploy" src="https://github.com/PrafullJ0shi/hackathon-log/actions/workflows/pages.yml/badge.svg"></a>
  <a href="https://prafullj0shi.github.io/hackathon-log/"><img alt="Live site" src="https://img.shields.io/badge/live-prafullj0shi.github.io-2B40B0"></a>
  <img alt="Stack: HTML, CSS and vanilla JavaScript" src="https://img.shields.io/badge/stack-HTML%20%C2%B7%20CSS%20%C2%B7%20vanilla%20JS-1B1B1F">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-1B1B1F"></a>
</p>

**Live site: https://prafullj0shi.github.io/hackathon-log/**

A public ledger of hackathons [Prafull Joshi](https://github.com/PrafullJ0shi) has entered, is building, or plans to enter. The page lists deadlines, project repositories, follow-ups that were sent (date and reply state only), and a column for certificates. Counts are computed from the data file. Nothing on the page is typed in by hand.

There are no recorded wins or certificates yet. LaunchPad Hacks results are due 10 Dec 2026.

## What the page shows

- Summary counts for entered, planned, registered, building, submitted, result-pending, won, certificates and follow-ups.
- Coming dates, drawn as a short timeline, with the next deadline and the next scheduled result marked.
- Up next, Active, Follow-ups, Done and Certificates.
- A GitHub section for [github.com/PrafullJ0shi](https://github.com/PrafullJ0shi): the public profile, pinned repositories, and recent public pushes, releases and new repositories. This is refreshed daily from the GitHub API. There is no contribution-graph badge.
- Events still to enter, and a collapsed list of events that were skipped.

All times are in Asia/Calcutta (IST).

## Project layout

```
index.html                 the page shell
css/                       design tokens and ledger styles
js/app.js                  reads the JSON files and draws the tables
data/hackathons.json       generated event ledger
data/github.json           generated GitHub section
data/manual/               follow-ups, extras and project links
data/sources/              sanitized copies of the source CSVs
scripts/build_data.py      builds data/hackathons.json
scripts/fetch_github.py    builds data/github.json and assets/avatar.jpg
fonts/                     Source Serif 4 and IBM Plex Sans (SIL OFL)
assets/                    banners, social preview, favicon, avatar
docs/UPDATING.md           how to refresh the data
docs/ROADMAP.md            what comes next
DESIGN.md                  design decisions, written before the code
CHANGELOG.md
```

## Updating the data

See [docs/UPDATING.md](docs/UPDATING.md). In short, edit a file under `data/manual/` or refresh the source CSVs, then run:

```bash
python3 scripts/build_data.py
python3 scripts/fetch_github.py
```

Python 3.10 or later is enough. There is no other dependency. Push to `main` and GitHub Pages deploys the site. A scheduled workflow also runs `fetch_github.py` once a day so the GitHub section stays current.

## Design

The page follows [DESIGN.md](DESIGN.md). It is set like a paper ledger: one accent colour, Source Serif 4 for titles, IBM Plex Sans for body and tables, hairline rules, and no card grid.

## License

The site is [MIT](LICENSE). The vendored typefaces in `fonts/` remain under the SIL Open Font License (see `fonts/SourceSerif4-OFL.txt` and `fonts/IBMPlexSans-OFL.txt`).
