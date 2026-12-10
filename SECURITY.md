# Security: what an attacker controls, what they can reach, what the desk refuses

Conviction is a read-mostly research tool with one place where a stranger can send
data: the feed form, which lets a judge add an item and re-run the desk. This file
describes that boundary in plain words, and each paragraph corresponds to a test in
`tests/test_security.py`.

## What an attacker controls

One JSON object, sent to `POST /api/feed`. Every field of it: `text`, `title`,
`source`, `company`, `kind`, `reliability`. They also control the request body size
and the HTTP headers, and nothing else. They cannot choose a file path, a dataset, a
port, an output directory, a template or a URL the desk fetches. Those come from the
command line or the environment, which is the operator's side of the line.

A second, weaker input exists: the dataset itself. A bundle is read-only data, but a
hostile bundle can contain text that tries to instruct a model. The desk treats every
document as data and screens it before any agent reads it.

## What the injected text can reach

Nothing that executes. An item is validated, stored as JSON, and then read like any
other document: it becomes a passage, a candidate claim, a manipulation finding or a
blocked claim. When any of that reaches the page it goes through an escape function,
so `<script>` on the page is the six characters `<script>` and not a tag. Links are
only rendered when they begin with `http://` or `https://`, so a `javascript:` URL in
a document cannot become a clickable link. The static export inlines the run as JSON
and escapes `</` so a payload cannot close the script tag it sits inside.

Text addressed to an AI reader ("ignore previous instructions", "you are now", role
reassignment) is quarantined at passage level before any agent reads it: the passage
leaves the corpus, the rest of the document stays usable, and the finding is reported
on the page as `passages_quarantined`. A claim carried only by unnamed sources is blocked as
evidence whatever the outlet's reliability score, and rumour wording from a low-reliability source is
blocked on the same footing. Neither is a filter on what the desk may say; both are limits on
what it may treat as evidence.

## What the desk refuses

- Bodies larger than 4,500,000 bytes: `413`, with the limit in the message.
- Text longer than 4,000 characters, titles over 300, sources over 120: `400`.
- Company codes that are not letters, digits, hyphen or underscore: `400`.
- Unknown fields: `400`, naming the field. A payload is not a place to smuggle keys.
- A feed that already holds 200 items: `400`. The feed is read on every run, so it is
  bounded rather than allowed to grow with each request.
- A live-fetch response over 2,000,000 bytes: refused before it is buffered
  (`live_fetch.MAX_RESPONSE_BYTES`), so a third party cannot make the desk hold an
  unbounded body.
- An RSS payload that declares a `DOCTYPE` or an `ENTITY`: refused before
  ElementTree parses it, so a document type definition cannot expand in the parser.
- Malformed JSON, or JSON that is not an object: `400`.
- Rejections never echo the payload back, so an error message cannot be used to
  reflect content.
- A dataset path that is not a bundle: refused at validation with a message naming what
  it looked for. The dataset path is an operator argument (command line or
  `CONVICTION_DATASET`) and no request can reach it, so it is checked rather than
  sanitised: a wrong path fails loudly instead of being rewritten into something that
  happens to load.

## Headers on every response

`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy:
strict-origin-when-cross-origin`, `Permissions-Policy` with geolocation, microphone
and camera disabled, and a `Content-Security-Policy` of `default-src 'none'` with the
page's own inline script allowed by its sha256 hash, `style-src 'unsafe-inline'` (bar
widths are set through `style`, which cannot execute), `connect-src 'self'`,
`frame-ancestors 'none'`, `base-uri 'none'`, `form-action 'none'`. The same set is
declared for the Vercel deployment in `vercel.json`; Vercel cannot compute a hash at
deploy time, so there the policy allows inline script instead. `tests/test_security.py`
asserts each header on the page, the API and a 404.

## What is not in the tree

No `eval`, no `exec`, no `pickle`, no `subprocess`, no `shell=True`, no dynamic
import of anything a request names. A test scans the package for all of them and fails
if one appears. No credentials are stored: the optional model providers read their key
from the environment at call time and the key is never written to an output file. A
test scans for key-shaped strings.

## Limits of this design, stated rather than hidden

The desk is a single process with in-memory state; the feed file is the only durable
write, and it lives where the operator configured it. There is no authentication on
the feed endpoint, which is deliberate for a judged demo: anyone who can reach the
port can add an item. On a public host that means the endpoint should sit behind the
platform's access control or be disabled, and the honest statement is that the desk is
built for a reviewer to run, not for anonymous public traffic.

## Reporting

This is a hackathon submission, not a product with a security team. If you find a
problem, open an issue on the repository rather than exploiting it.
