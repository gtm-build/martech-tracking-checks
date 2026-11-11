# Taking over a site's tracking stack

A method for taking control of a site's Google Tag Manager, GA4, Search Console, Bing Webmaster Tools and Microsoft Clarity in one ordered run. Every change goes through an API where one exists, and every change is read back. Each trap that came up in two earlier takeovers is a step below: what goes wrong, how you can tell, and what to do instead.

Every project value is a `<placeholder>`. This is a method and holds no status. Track progress in your own task and in the checklist in section 8.

The scripts are in `takeover/` and `checks/`. Every script that writes has a dry run by default and changes nothing without `--execute`. The Google scripts need `google-api-python-client` and `google-auth` (`pip install -r requirements.txt`). The Bing, served-check and secret scripts, and both checks, use the Python standard library only.

Vendor behaviour in this document was seen in use in 2026, while running the method on real sites. It is not quoted from vendor documentation. Vendor APIs, limits, permissions and screens change, so check the vendor's own page before you rely on any of it.

## 1. What the takeover is, and when to run it

Run it when someone else set up the site's tracking and it is now moving under your control: an agency or contractor leaves, a site is handed over, or the stack has never run through one service account. Run it once per site, start to finish, in the order of section 4.

The end state:

- One service account holds Tag Manager Publish, GA4 Editor and Search Console Full. Every container change is made through the API, versioned, published and proven on the live site.
- GA4 event data retention is set to `FOURTEEN_MONTHS`, the lead event is a key event, and every parameter the container sends has a custom dimension.
- Search Console and Bing Webmaster Tools hold the sitemap. Microsoft Clarity runs through the container, never through the site's code.
- The previous operator holds no seat anywhere your logins can see.
- IDs are recorded by variable name. No secret value has appeared in a chat, a screenshot or a shared folder.

## 2. The inputs

Collect these before step 1 ends. A missing row is a blocker. Write it down; do not guess it.

| Input | Why the run needs it |
|---|---|
| The production domain, and access to its DNS | Search Console ownership by DNS TXT record (step 21). A DNS edit is the owner's own action |
| The Google Cloud project that owns the service account, and the service account's email | One identity for Tag Manager, GA4 and Search Console (steps 5 to 7) |
| The env file, and the variable that holds the key path (default `GOOGLE_SA_KEY_PATH`) | Every Google script reads the key path by variable name |
| Whether the Cloud organisation restricts sharing to its own domain | Decides whether step 6 runs |
| The Tag Manager account and container (`accounts/<a>/containers/<c>`, `GTM-<id>`) | Steps 8 to 17 |
| The GA4 account, property (`properties/<id>`) and measurement ID (`G-<id>`) | Steps 9, 10 and 19 |
| The Search Console property (`sc-domain:<domain>` or a URL prefix) | Steps 7 and 21 |
| Who can change the site's code, and how a change reaches the live site | Step 20 |
| The previous operator's identities (emails, logins) | Step 25 |
| Who will own each NEW account (Microsoft Clarity, Bing Webmaster Tools) | An account belongs to the login that made it. Record the owner before you create it (step 1) |
| The owner, present for sign-ins and DNS edits | Browser sign-ins with two-factor and DNS edits are the owner's own actions |

## 3. Rules for every step

- Credentials never reach a screenshot, a chat, a command line or the project folder. A secret moves from the browser into a FILE, then into its named line in the env file with `takeover/secret_file_route.py`, and the capture file leaves the project folder. Only lengths, shapes and true or false are ever printed. A key file stays where you keep credentials and is referenced by variable name. To confirm which account a key belongs to, read only its `type`, `project_id` and `client_email` fields. Step 3 is the trap behind this rule.
- Dry run first, then `--execute`.
- Every write is read back. A return code is not a read-back. The checks in section 6 are never skipped. If you judge one unnecessary, write it down as a known gap and get the owner's approval before you go on.
- Record IDs, never values. IDs go in the env file by variable name and in your record of the site's platforms (step 26).
- Back up before you change anything, and keep the backup outside the folder you change.

## 4. Order of work

| Phase | Steps | Surfaces |
|---|---|---|
| A. Before any change | 1 to 4 | Inputs, the file route for secrets, what the site serves today |
| B. Google | 5 to 21 | Cloud project, Tag Manager, GA4, the site's lead event, Search Console |
| C. Microsoft, and where the container loads | 22 to 24 | Bing Webmaster Tools, Microsoft Clarity, container placement |
| D. Seats | 25 | Every account your logins can see |
| E. Close | 26 | Records and clean-up |

Phase B comes before C because the Bing import (step 22) reads the Search Console property, and the Clarity tag (step 23) is published through the container.

## 5. The steps

### Phase A. Before any change

#### 1. Collect the inputs and name the owner of every new account

Fill in section 2 on your task. Before you create a new account, record which login will own it. The account belongs to the login that made it and leaves with that person.

#### 2. Set up the file route for secrets before the first one appears

Name three folders on the checklist: the capture folder (with the Playwright MCP server, its output folder, `.playwright-mcp`), a backup folder outside the project, and a move-out folder outside the project. The commands are `secret_file_route.py set` (capture file into a named env line, with a `--shape` regex, and `--must-change` for a rotation), `generate` (a new secret straight into the env file) and `compare` (is a read-back equal to the env value).

#### 3. Trap: a screenshot of a page that shows secrets

A key page, a token page or a settings form can show values in clear text. A screenshot of it, read back into an AI session or pasted into a chat, puts every visible value into the transcript. In one run a single screenshot of a filled form exposed a token and a secret, and both had to be rotated.

You can tell because you are about to take or read a screenshot of a page that shows a value field, a "reveal" control or a token you just created. The value enters the session when the image is read.

Instead, read the form through the page's DOM and return key NAMES and value LENGTHS only, or save a page snapshot to a file. If a value was exposed, rotate it before anything else, through the file route: capture the new value to a file, run `secret_file_route.py set --must-change`, and delete the old one. Then move the screenshot out of the project.

#### 4. Read what the site serves today

No credentials needed. Record each item in your platforms record, with the date.

- The container the production HTML loads. `checks/tag_load_check.py --container-id GTM-<id> https://<domain>/` lists every `GTM-` id in the served HTML. When your records name two container IDs, the served one is the live one.
- What Google serves for it: `takeover/gtm_served_check.py --container-id GTM-<id> --expect <a tag or event name>`.
- Where it loads (step 24).
- `robots.txt`, `sitemap.xml` (count the URLs), and the domain's TXT records (step 21).

### Phase B. Google

#### 5. Use one service account and turn on its APIs

On the service account's Cloud project, turn on the Tag Manager API, the Google Analytics Admin API and the Google Search Console API. Add the Google Analytics Data API if you will pull reports; no script here uses it. Use one service account. A second key adds a file to guard and does not reduce exposure. To revoke access on one surface, remove the account from that surface.

An API that is off answers 403 `SERVICE_DISABLED` and names the project number. "On in the console" and "answers a call" are two different checks, so re-run the call that failed.

#### 6. If the Cloud organisation restricts sharing to its own domain

When your login is in another Google Workspace and the organisation's domain-restricted sharing policy refuses to add it to the project, set a PROJECT-level override of `iam.allowedPolicyMemberDomains` that adds your Workspace customer ID beside the organisation's own. Leave the organisation policy alone. Early attempts can be refused while the override spreads, so retry before you diagnose.

#### 7. Grant the service account on each surface, then prove each grant

As the owner, in the browser:

- Tag Manager: container user management, permission Publish (it includes Read, Edit and Approve), and account permission User.
- GA4: account or property access, Editor.
- Search Console: users, Full.

Then prove each grant with a read through the API. `gtm_probe.py --env <env>` must list the container. `ga4_gsc_probe.py --env <env>` must list the property, its stream and key events, and the Search Console site with 28 days of queries. An empty list means the grant is missing or has not spread yet. It says nothing about any person's access.

If a step must run as a person instead of the service account: in one run, a Workspace app-access policy blocked the Tag Manager scope through the gcloud SDK ("This app is blocked"). A scoped token from Google's OAuth 2.0 Playground, signed in as the operator, worked.

#### 8. Export the live container before you change it

`gtm_export.py --env <env> --container accounts/<a>/containers/<c> --out <archive folder>`. The export holds the live version and every workspace. Rollback means publishing the exported version, so name it in every version's notes (step 15).

#### 9. Read GA4's settings before you build anything

`ga4_gsc_probe.py --env <env> --property properties/<id>`. When its switches are on, enhanced measurement already sends page changes, scrolls, outbound clicks, site search, video, file downloads and form interactions. The container adds only what enhanced measurement does not send.

Tag Manager is the only tracking snippet in the site's code. The GA4 Google tag lives inside the container. A second GA4 snippet in the code counts every page view twice.

#### 10. Build the tracking layer in a new workspace

`gtm_build_tracking_layer.py --container accounts/<a>/containers/<c> --ga4-id G-<id> --site-domain <domain>` prints every body. Read it, then add `--env <env> --execute`. It builds in a NEW workspace and publishes nothing: 5 variables, 7 triggers and 7 GA4 event tags (`scroll_depth` at 25, 50 and 75 percent, `click_phone`, `click_email`, `internal_link_click`, `button_click`, and the two custom events the site pushes, by default `generate_lead` and `form_error`). It warns when the workspace has no Google tag for the measurement ID; add one before you publish. Steps 11 to 14 are built into the script.

#### 11. Trap: built-in variable names must match the API exactly

A guessed name fails. In one run `scrollDirection` was wrong (the API name is `scrollDepthDirection`), and `newHistoryUrl` and `oldHistoryUrl` are not supported in a web container. A batch create fails whole on one bad name, so nothing gets enabled.

You see HTTP 400 "container.enabledBuiltInVariable: Built-in variable type is not supported in the container."

Enable built-ins ONE AT A TIME and collect the rejects. The 28 names in `gtm_build_tracking_layer.py` were accepted by the API in that run. For any other built-in, enable it alone first and read the 400.

#### 12. Trap: the Tag Manager API has a per-minute query limit

A fresh build makes about 50 requests (count them in the build script). Without a pause, a build stopped part-way and left a half-built workspace.

You see HTTP 429 `rateLimitExceeded`, "Quota exceeded for quota metric 'Queries' and limit 'Queries per minute per user' of service 'tagmanager.googleapis.com'".

Every Tag Manager script here pauses 4.3 seconds before each request (`--throttle 4.3`), which is under 14 requests a minute. The build is safe to re-run: wait one minute and run it again, and anything that already exists by name is skipped.

#### 13. Trap: a colon in a name

A natural name such as "Link Click - tel:" is refused, and the build stops at the triggers.

You see HTTP 400 "name: The name contains invalid character: ':'."

Use no colon in any workspace, variable, trigger or tag name ("Link Click - tel"). The build and tag scripts refuse a colon before the first request.

#### 14. Trap: a Data Layer Variable sends `false` when its version is typed as text

In one run the two Data Layer Variables were created with `dataLayerVersion` as a text parameter, and the lead event reached GA4 with `form_name=false`.

You see it in the render check (step 17): the parameter reads `false` while the page pushed a real value.

`dataLayerVersion` is an INTEGER parameter with value 2, and `setDefaultValue` is false. The build script creates them this way.

#### 15. Create the version and publish

`gtm_publish.py --workspace accounts/<a>/containers/<c>/workspaces/<w> --version-name "<name>" --notes "<what changed>. Rollback: publish version <n>."` prints the workspace's changes and conflicts. Add `--env <env> --execute` to publish. It stops on a compiler error or a merge conflict, then reads the LIVE version back and compares it with the one just published.

The credential carries the read scope beside the publish scopes. In one run the publish worked and the live read straight after it failed with 403 "Request had insufficient authentication scopes".

#### 16. Trap: the browser keeps the old gtm.js after a publish

A browser that loaded the page before the publish keeps its cached `gtm.js`. In one run the first check of a new tag showed nothing, because the browser still ran the previous version.

You can tell because the page lacks the new behaviour (a new tag's global, such as `window.clarity`, is undefined, or a new event never fires) while `gtm_served_check.py --container-id GTM-<id> --expect <new string>` shows Google serving it.

Run the served check first. Then, in the browser, fetch `gtm.js` with a forced reload (a `fetch` with `cache: 'reload'`, or a hard reload of the page) before the render check. If the served check itself misses the string, wait a minute and re-run it, then read the live version in the Tag Manager screen.

#### 17. Render check after EVERY publish

Never skipped, and never replaced by Tag Manager Preview alone. Use a real browser on the PRODUCTION domain, never a preview host, after step 16's forced reload.

Load a page, scroll past 25, 50 and 75 percent, click a phone link, an email link, an internal link and a button, and submit the lead form once with a test enquiry marked as a test in its own fields (it reaches the site's real inbox). Then read the GA collect requests (`google-analytics.com/g/collect`): every event name appears, each answers 204, the key events carry `_c=1`, and each parameter holds a real value (step 14).

A tag that the container injects is never in the served HTML. Checking the page source for it tests the wrong layer and reads a live tag as missing.

#### 18. Trap: GA redacts email addresses

The email click event looks broken, and the natural fix (change the tag, or switch redaction off) is wrong.

You see the `click_email` hit answer 204 and carry `ep.link_text=(redacted)` and `ep.link_url=mailto%3A(redacted)`.

Count the event as working. Leave redaction on, and never send an address as an event parameter.

#### 19. Set the GA4 property

```
ga4_admin_setup.py --property properties/<id> --env <env>
  --key-event generate_lead --key-event click_phone --key-event click_email
  --custom-dimension "link_text=Link text" --custom-dimension "link_url=Link URL"
  --custom-dimension "link_domain=Link domain" --custom-dimension "percent_scrolled=Percent scrolled"
  --custom-dimension "form_name=Form name" --custom-dimension "form_location=Form location"
```

Read the plan, then add `--execute`. Event data retention moves from `TWO_MONTHS`, the setting seen on the properties taken over, to `FOURTEEN_MONTHS`, so explorations can reach further back. The script reads every write back.

#### 20. Make the site push the lead event

A form that submits through `fetch` fires no native submit event, so the container can only count attempts. The site pushes `generate_lead` to the data layer when its form endpoint answers with a 2xx status, and `form_error` otherwise, each with `form_name` and `form_location`:

```js
// After the form endpoint answers. Names match the build script's defaults.
window.dataLayer = window.dataLayer || [];
window.dataLayer.push({
  event: response.ok ? "generate_lead" : "form_error",
  form_name: "contact",
  form_location: "footer"
});
```

This is a change in the site's code, made through the site's own review process. Once it is live, run step 17 again.

#### 21. Search Console: the sitemap, and ownership when the previous operator is the only verified owner

`gsc_submit_sitemap.py --site sc-domain:<domain> --sitemap https://<domain>/sitemap.xml --env <env>`, then add `--execute`. It refuses a sitemap that does not answer 200 with entries, and reads the sitemap list back.

If the previous operator is the only VERIFIED owner: the owner adds their own Search Console TXT record in DNS, Search Console verifies it, the owner deletes the previous operator's TXT record, and only then is the seat removed. Check the TXT records on the domain's own name servers and on public resolvers, printing only the first 6 characters of each token: `nslookup -type=TXT <domain> <name-server>`. A public resolver can hold the old record until its TTL runs out. Re-read the user list after a fresh page load. Verification tokens are public DNS records, not secrets.

### Phase C. Microsoft, and where the container loads

#### 22. Bing Webmaster Tools, by import from Search Console

Sign in with the Google account and import the site from Search Console (Bing asks for read-only Search Console access). Import only this site's own properties, and submit the sitemap. Create the API key in the browser and file it through the route (step 2) as `BING_WEBMASTER_API_KEY`. Prove it with `bing_webmaster_probe.py --env <env>`: the site must be listed as verified.

An imported site has no meta tag, no `BingSiteAuth.xml` and no DNS record. On-site probes therefore show which verification METHOD was used, never whether the site is verified. The API read is the check.

#### 23. Microsoft Clarity, through the container

Before any recording starts, two things are true: the privacy policy names session recording and is LIVE (read the published page), and the consent behaviour is decided and written down (consent defaults can apply to some regions only).

Then create the Clarity project in the browser, set the masking level you chose, save the Clarity snippet to a file, and run `gtm_add_html_tag.py --container accounts/<a>/containers/<c> --workspace-name "<name>" --tag-name "Clarity - session recording" --html-file <snippet file>`. Dry run first, then add `--env <env> --execute`, then steps 15 to 17. Never paste the snippet into the site's theme or code.

Exclude your own IP address with Clarity's own setting, connect Clarity to GA4 if you want that, and invite the team.

#### 24. The container loads from the head of every page

`checks/tag_load_check.py --container-id GTM-<id> https://<domain>/ https://<domain>/<path>` on the home page and one page per template. A page passes when there is exactly one loader, it sits inside `<head>`, the noscript iframe is the first element after `<body>`, and no `afterInteractive` injection is left. A loader near the end of the body, or one missing from the served HTML and injected later by script, starts every tag late. If your setup leaves out the noscript iframe on purpose, read that line of the report and decide.

Where a consent plugin manages the snippet, move it with that plugin's own placement setting so the consent control survives, and confirm the plugin still lists it. In one run the container sat near the end of the page, placed there by a consent plugin, and the plugin's own placement setting moved it into the head with consent control intact. Whether to change how a site loads is the site owner's decision. This step measures.

### Phase D. Seats

#### 25. Remove the previous operator everywhere your logins can see

GA4 accounts and properties, Tag Manager accounts and containers, Search Console properties (step 21 first if they are the verified owner), Bing Webmaster Tools and Clarity users, and any other account from section 2 they could reach. Sweep every account your logins can see, not only this site's: a contractor often holds seats on related accounts too. Re-read each list after a fresh load, and record each removal and each absence on the checklist. A seat that belongs to another project is reported to that project, not removed quietly.

### Phase E. Close

#### 26. Record the IDs, move the files out, close the checklist

Add the IDs to the env file by variable name (container path, container ID, GA4 property, measurement ID, Search Console site, Clarity project ID) and record them, with dates, in your platforms record. Move every capture file, snapshot and screenshot out of the project folder. Tick the checklist with the evidence for each line.

## 6. Checks that are never skipped

| Check | Step |
|---|---|
| Each grant proved by a read through the API | 7 |
| The live version read back after every publish | 15 |
| The served `gtm.js` carries the new version, then a forced browser reload | 16 |
| Render check on the production domain after every publish: every event, 204, real parameter values | 17 |
| GA4 settings read back | 19 |
| Sitemap listed after submit; Search Console users re-read after a fresh load | 21 |
| Bing key proved through the API, not by on-site probes | 22 |
| Container loader in the head of every template | 24 |
| Every seat list re-read after a fresh load | 25 |

## 7. The scripts

Run any of them with `--help`.

| Script | What it does | Steps |
|---|---|---|
| `checks/tag_load_check.py` | Lists the containers a page serves and checks the loader sits in the head | 4, 24 |
| `takeover/gtm_served_check.py` | Checks what Google serves for the container | 4, 16 |
| `takeover/gtm_probe.py` | Lists the Tag Manager accounts and containers the key can read | 7 |
| `takeover/gtm_export.py` | Exports the live version and every workspace to JSON | 8 |
| `takeover/gtm_build_tracking_layer.py` | Builds the GA4 event layer in a new workspace | 10 to 14 |
| `takeover/gtm_publish.py` | Versions a workspace, publishes it, reads the live version back | 15 |
| `takeover/gtm_add_html_tag.py` | Adds a vendor snippet (Clarity, HubSpot) as a Custom HTML tag in a new workspace | 23 |
| `takeover/ga4_gsc_probe.py` | Proves the GA4 and Search Console grants; reads the property's settings | 7, 9 |
| `takeover/ga4_admin_setup.py` | Sets retention, key events and custom dimensions, and reads them back | 19 |
| `takeover/gsc_submit_sitemap.py` | Submits a sitemap and lists it back | 21 |
| `takeover/bing_webmaster_probe.py` | Proves a Bing Webmaster API key and lists the sites it can see | 22 |
| `takeover/secret_file_route.py` | Files, generates and compares secrets without printing them | 2, 3, 22 |

## 8. The checklist

Done means: the site's Google and Microsoft tracking accounts run under your own logins and one service account, tracking is proven on the live site, and the previous operator holds no seat.

Save this in your own records as `tracking-takeover-checklist-<YYYY-MM-DD>.md` and tick each line with its evidence.

```
# Tracking takeover checklist: <domain>, <YYYY-MM-DD>

- [ ] Collect the inputs; name the owner of every new account (step 1)
- [ ] Name the capture, backup and move-out folders (step 2)
- [ ] Never screenshot a page that shows values; rotate anything exposed (step 3)
- [ ] Record the served container, sitemap, robots and TXT records (step 4)
- [ ] Turn on the Google APIs; re-run any 403 call (step 5)
- [ ] Add the project-level domain override if sharing is restricted (step 6)
- [ ] Grant the service account on all three surfaces; run both probes (step 7)
- [ ] Export the live container to the archive (step 8)
- [ ] Read GA4 enhanced measurement and settings before building (step 9)
- [ ] Dry-run, then build the tracking layer in a new workspace (step 10)
- [ ] Enable built-ins one at a time; record any rejects (step 11)
- [ ] Keep the 4.3 second pause; re-run after any 429 (step 12)
- [ ] Use no colon in any name (step 13)
- [ ] Confirm both Data Layer Variables are integer-typed (step 14)
- [ ] Publish with a rollback note; read the live version back (step 15)
- [ ] Run the served check, then force-reload gtm.js in the browser (step 16)
- [ ] Render-check every event on production: 204 and real values (step 17)
- [ ] Accept redacted email parameters; leave redaction on (step 18)
- [ ] Set retention, key events and custom dimensions; read back (step 19)
- [ ] Ship the site's lead and error pushes; render-check again (step 20)
- [ ] Submit the sitemap; move Search Console ownership if needed (step 21)
- [ ] Import the site to Bing; file and prove the API key (step 22)
- [ ] Publish the privacy wording, then install Clarity through the container (step 23)
- [ ] Confirm the container loader sits in the head of every template (step 24)
- [ ] Remove the previous operator everywhere; re-read every list (step 25)
- [ ] Record IDs by name, move files out, tick this file (step 26)
```

## Where this method came from

It was written from two real takeovers in 2026 and made generic for this repo. Client names, IDs, domains and figures were removed. The traps are kept as they were seen.
