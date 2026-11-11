# UTM convention

The rule for every campaign link that points at your site. `checks/utm_check.py` enforces it, so change the two together. A test in `tests/test_utm_check.py` fails when the table in section 2 and the code disagree.

Every example uses `www.example.com` as the site and invented campaign names. Put your own host in `--host` or in a rules file, and your own programme and audience words in section 3.

## 1. The rule

Every link you put in an ad, a post, a newsletter, an email, a QR code or a partner page carries `utm_source`, `utm_medium` and `utm_campaign`.

Values are lower case, letters and digits only, with words joined by `_`. Never a space, never a hyphen. Google says parameter values are case sensitive (source 1), so `LinkedIn` and `linkedin` show up as two different sources in your reports.

Source and medium come from the table in section 2. Only the pairs listed there are allowed. The campaign name follows section 3. `utm_content` and `utm_term` are optional; section 4 says what they are for.

No parameter ever carries a name, an email address, a phone number or any other personal data.

Links point at one host, over `https`. Use the host that serves the page directly, not a domain that redirects to it (section 6).

Build each link with the script, or check it with the script before it goes anywhere. Do not use a hand-typed link.

## 2. Allowed source and medium pairs, and where GA4 puts them

GA4 picks the channel from source and medium together (source 2). The paid social and paid search rules only fire when the source is on Google's own source list (source 3). Any pair not in this table is rejected.

| utm_source | utm_medium | GA4 channel group | Use |
|---|---|---|---|
| `lemlist` | `email` | Email | Links in an email sequence sent from lemlist |
| `newsletter` | `email` | Email | Your own newsletter |
| `linkedin` | `social` | Organic Social | Posts, comments and direct messages |
| `linkedin` | `paid_social` | Paid Social | LinkedIn ads |
| `facebook` | `social` | Organic Social | Organic Facebook posts |
| `facebook` | `paid_social` | Paid Social | Facebook ads and retargeting |
| `instagram` | `social` | Organic Social | Organic Instagram posts |
| `instagram` | `paid_social` | Paid Social | Instagram ads and retargeting |
| `tiktok` | `paid_social` | Paid Social | TikTok ads |
| `google` | `cpc` | Paid Search | Google Ads search campaigns |
| `bing` | `cpc` | Paid Search | Microsoft Advertising search campaigns |
| `google` | `display` | Display | Google display and retargeting banners |
| `google` | `organic` | Organic Search | Google Business Profile links only |
| `partner` | `referral` | Referral | Links you give to partners and directories |
| `whatsapp` | `whatsapp` | Organic Social | WhatsApp messages (WhatsApp is on Google's social source list) |
| `sms` | `sms` | SMS | Text messages |
| `print` | `qr` | Unassigned | QR codes on printed material (GA4 has no print rule) |
| `print` | `print` | Unassigned | Short links on printed material |

`meta` is rejected as a source. It was not on Google's source list when the list was read (source 3), so `meta` with `paid_social` lands in Paid Other. Use `facebook` or `instagram`.

`newsletter` is a source, never a medium. GA4 puts a link in Email only when the source or the medium is `email` (source 2).

To add a tool, add its pair to a rules file (`checks/utm-rules.example.json` shows the format), and write down here which channel group it lands in.

## 3. The campaign name: `yyyymm_programme_audience_variant`

Four parts, joined by `_`.

1. `yyyymm` is the month the campaign starts.
2. `programme` is what the link serves. For example `webinar`, `demo`, `guide`, `newsletter`, `retarget`, `brand`.
3. `audience` is one of your segments, or `all`. For example `finance`, `retail`, `manufacturing`, `all`.
4. `variant` is `a`, `b` or `c` for a split test, or the item number: `issue1`, `post3`.

Keep your own list of programmes and audiences in this section, so everyone uses the same words. The script checks the shape (four parts and a real month), not the words.

Three examples, all placeholders:

```
Email sequence from lemlist, finance audience, first variant:
https://www.example.com/guide?utm_source=lemlist&utm_medium=email&utm_campaign=202611_guide_finance_a

LinkedIn organic post number 3, a carousel, pointing at the blog:
https://www.example.com/blog?utm_source=linkedin&utm_medium=social&utm_campaign=202611_guide_all_post3&utm_content=carousel

Google Ads search campaign, December, first sitelink (built by the script, section 5):
https://www.example.com/pricing?utm_source=google&utm_medium=cpc&utm_campaign=202612_demo_finance_a&utm_content=sitelink1
```

## 4. Optional parameters

`utm_content` names the creative or the position when one campaign has more than one link: `carousel`, `sitelink1`, `banner300x250`, `cta2`.

`utm_term` is the paid keyword on a search ad, joined with `_`: `plant_maintenance_software`.

Never put an ad platform ID in either. A long numeric campaign ID reads as a phone number and is rejected.

## 5. Where the rule is enforced

```
python checks/utm_check.py --host www.example.com <url> [<url> ...]
python checks/utm_check.py --host www.example.com --file links.txt
python checks/utm_check.py --host www.example.com --build --source google --medium cpc --campaign 202612_demo_finance_a --content sitelink1 --path /pricing
python checks/utm_check.py --rules my-rules.json <url> [<url> ...]
```

The script rejects: a missing required parameter, a source or medium outside the table, a pair not in the table, upper case, a space or a hyphen inside a value, a campaign off the pattern, a host other than the one you allow, `http`, an `@` or a run of 7 or more digits inside a value, an unknown `utm_` parameter, and a duplicate parameter.

`--build` runs the same check and refuses to print a link that fails it.

## 6. Redirects

A redirect from a second domain to your site may keep the parameters today. Nobody tests a redirect again after it is set up, and a hop that drops the query string loses the campaign without any error. So the rule names the host that serves the page directly. Before you allow a second host, follow one tagged link through its redirect and confirm all three parameters arrive.

## 7. The person pasting is the gate

Nothing fires inside the ad platform, the email tool or the scheduler. The check runs before the paste. Feed every link builder (Google Ads, Meta Ads Manager, TikTok, lemlist, the LinkedIn scheduler, the newsletter tool, any QR generator) the URL the script printed, never a hand-typed one.

## 8. Sample run

Run on 2026-11-11 with the first command in section 5 on nine invented links. Exit code 1, because at least one link failed. `tests/test_utm_check.py` re-runs every line below and fails if the output changes.

```
OK https://www.example.com/guide?utm_source=lemlist&utm_medium=email&utm_campaign=202611_guide_finance_a
OK https://www.example.com/blog?utm_source=linkedin&utm_medium=social&utm_campaign=202611_guide_all_post3&utm_content=carousel
FAIL utm_medium newsletter not in vocabulary (cpc, display, email, organic, paid_social, print, qr, referral, sms, social, whatsapp) https://www.example.com/?utm_source=linkedin&utm_medium=newsletter&utm_campaign=202611_newsletter_all_issue1
FAIL host is example.com, need www.example.com https://example.com/?utm_source=google&utm_medium=cpc&utm_campaign=202612_demo_all_a
FAIL utm_source meta is rejected: use facebook or instagram (meta is not on Google's source list, so it lands in Paid Other) https://www.example.com/?utm_source=meta&utm_medium=paid_social&utm_campaign=202611_retarget_all_a
FAIL utm_content contains @ (no personal data in a parameter) https://www.example.com/?utm_source=lemlist&utm_medium=email&utm_campaign=202611_guide_finance_a&utm_content=person@example.com
FAIL utm_content contains a digit string that looks like a phone number https://www.example.com/?utm_source=google&utm_medium=cpc&utm_campaign=202612_demo_all_a&utm_content=1234567890
FAIL upper-case in utm_source https://www.example.com/?utm_source=LinkedIn&utm_medium=social&utm_campaign=202611_guide_all_post3
FAIL hyphen in utm_campaign, join tokens with _ https://www.example.com/?utm_source=linkedin&utm_medium=social&utm_campaign=guide-november
```

In Git Bash on Windows, `--path /pricing` can be rewritten into a Windows path before Python sees it. Run the build from PowerShell or cmd, set `MSYS_NO_PATHCONV=1`, or write the path without its leading slash (`--path pricing`); the script adds the slash.

## Sources

Google changes these pages, so read them again before you rely on the table in section 2.

1. [URL builders: Collect campaign data with custom URLs](https://support.google.com/analytics/answer/10917952), as of 2026-09-14, when it was last read for this convention: the three parameters to always use, and that parameter values are case sensitive. The page carried no date of its own.
2. [Default channel group](https://support.google.com/analytics/answer/9756891), as of 2026-09-14: the channel rules behind section 2. The page carried no date of its own.
3. The GA4 source categories list, a PDF download linked from source 2, as of 2026-09-14: which sources Google lists as search (`google`, `bing`) and as social (`linkedin`, `facebook`, `instagram`, `tiktok`, `whatsapp`). `meta`, `lemlist`, `newsletter`, `sms`, `partner`, `print` and `qr` were not on it.
