# martech-tracking-checks

Checks every campaign link against your UTM rules, and checks that your Tag Manager tag loads at the top of the page, before a campaign goes out.

It also holds a step-by-step method, with scripts, for taking over a site's Google Tag Manager, GA4, Search Console, Bing Webmaster Tools and Microsoft Clarity. Every change goes through an API where one exists and is read back.

## Why it exists

Campaign reports go wrong quietly. GA4 treats parameter values as case sensitive, so `utm_source=LinkedIn` in one post and `linkedin` in the next show up as two sources ([Google: URL builders](https://support.google.com/analytics/answer/10917952), as of 2026-09-14). A link tagged `utm_source=meta` with `utm_medium=paid_social` lands in Paid Other instead of Paid Social, because `meta` was not on Google's source list ([Google: Default channel group](https://support.google.com/analytics/answer/9756891) and the source list it links, as of 2026-09-14). Nobody sees it until the report is wrong, and by then the campaign has run.

A Tag Manager loader near the end of the page, or one a script adds after the page loads, starts every tag late. The Tag Manager screen still shows the container as published. Only the HTML the site serves shows where the loader sits.

When a site changes hands, its tracking usually sits in someone else's accounts and was set up by hand. The method here moves it under one service account and proves each change on the live site.

## What is in it

| Path | What it is |
|---|---|
| `checks/utm_check.py` | Checks campaign links against the convention, or builds a link that passes it |
| `checks/tag_load_check.py` | Checks where the Tag Manager loader sits in the HTML a page serves |
| `checks/utm-rules.example.json` | The convention as a settings file: your hosts, your pairs, your campaign pattern |
| `docs/utm-convention.md` | The UTM convention: allowed source and medium pairs, the GA4 channel each pair lands in, the campaign name pattern |
| `docs/playbook-tracking-takeover.md` | The takeover method, in 26 steps |
| `takeover/` | 11 scripts the method runs, for the Tag Manager, GA4, Search Console and Bing Webmaster APIs, plus a helper that files secrets without printing them |
| `tests/` | Offline tests, with invented links and served-HTML fixtures |

## How it works

The UTM check reads each link and stops at the first rule it breaks. A link must use `https` and your own host. It must carry `utm_source`, `utm_medium` and `utm_campaign`. Values are lower case, with words joined by `_`. Source and medium must be one of the allowed pairs. The campaign name must follow `yyyymm_programme_audience_variant`. No value may hold an `@` or a phone-number-like run of digits. Each link gets one line, `OK <url>` or `FAIL <reason> <url>`, and the exit code is 1 when any link fails, so it can sit in a script or a CI job. `--build` makes a link from its parts and refuses to print one that fails.

The tag load check fetches a page (or reads a saved copy) and finds the script that loads `gtm.js` for your container. It passes a page when there is exactly one loader, the loader is inside `<head>`, the noscript iframe is the first element after `<body>`, and no "load after the page is interactive" injection is left. It also lists every `GTM-` container id in the page, so you can see which container is live. On Next.js sites it ignores the copy of the snippet inside the framework's page data, which the browser never runs.

The takeover method runs in five phases: read what the site serves, take over Google, then Microsoft, remove the previous operator's seats, and close. Every script that writes has a dry run by default and needs `--execute` to change anything. Keys are read from an env file by variable name and never printed.

## Install and use

Tested on Python 3.13. The two checks need only the standard library.

```
git clone <this repo>
cd martech-tracking-checks

python checks/utm_check.py --host www.example.com "https://www.example.com/events?utm_source=linkedin&utm_medium=social&utm_campaign=202611_webinar_all_post1"
python checks/utm_check.py --host www.example.com --file links.txt
python checks/utm_check.py --rules checks/utm-rules.example.json --file links.txt
python checks/utm_check.py --host www.example.com --build --source google --medium cpc --campaign 202612_demo_finance_a --path pricing

python checks/tag_load_check.py --container-id GTM-XXXXXXX https://www.example.com/ https://www.example.com/blog
python checks/tag_load_check.py --container-id GTM-XXXXXXX --from-file saved-page.html
```

Copy `checks/utm-rules.example.json`, put in your own host, and add or remove pairs. Then write the same change into your copy of `docs/utm-convention.md`, so the people building links read the same rules the script applies.

For the takeover scripts:

```
pip install -r requirements.txt
cp env.example .env        # then set GOOGLE_SA_KEY_PATH to your key file's path
python takeover/gtm_probe.py --env .env
```

Then follow `docs/playbook-tracking-takeover.md` from step 1. Every script prints its own help with `--help`.

Run the tests from the repo folder:

```
python -m unittest discover -s tests
```

The tests never touch the network. A guard blocks every connection while they run, and one test proves the guard fires.

## Limits

- The UTM check only sees the links you give it. Nothing runs inside the ad platform or the email tool, so the person pasting the link is the gate.
- The tag load check reads served HTML with regular expressions, not a browser. It does not run JavaScript. A tag that the container adds (Clarity, HubSpot) is never in the served HTML; check those with the browser render check in step 17 of the playbook.
- Some sites serve different HTML to a script than to a browser. If a fetch looks wrong, save the page from a browser and use `--from-file`.
- The tag load check fails a page with no noscript iframe right after `<body>`. If your setup leaves it out on purpose, read that line of the report and decide.
- The takeover scripts come from two real takeovers. In this repo they have only run offline: the tests cover input checks, dry runs and key handling. The API calls have not been run since the scripts were made generic. Try each one with its dry run first.
- The method covers the tracking accounts only. It does not cover the site's CMS or hosting.
- Vendor APIs, limits, prices and plans change. The vendor behaviour in the playbook was seen in use in 2026 and is not quoted from vendor documentation, and the GA4 channel table in the convention carries the date its sources were read. Check the vendor's own page before you rely on any of it.

## Built with

Built with Claude Code.

## Licence

MIT. See [LICENSE](LICENSE).

Last updated: 2026-12-02
