# Security at Thriftor

Thriftor runs inside your systems and records costs, not content. The only thing that reaches us is a monthly statement of dollar totals per step. This page says what we hold, who else touches it, which controls you keep, and what we haven't done yet.

## What reaches us, and what doesn't

| Data | What happens to it |
| --- | --- |
| **Never leaves your environment** | Prompts, answers, tool calls, API keys, per-call records, and the salt that protects your user ids. |
| **Reaches us, once a month** | The savings statement: dollar totals per step, which you review and can rename before sending. |
| **Reaches us if you choose** | Ledger files, if you'd rather send them than have us read them where they are. They hold token counts, prices and fingerprints, never text. |
| **Never sent** | Telemetry. There is no call home, and no online licence check: a Pro licence is a signed file checked on your machine. |

You can confirm this yourself by running a trial with outbound traffic blocked to everything except your model provider. The [technical page](../docs/data-and-security/) lists every field the ledger keeps.

## Controls you keep

- **Where calls may go.** You write an allow-list of providers and regions per step. Thriftor never moves a call to a model outside it, and shows where every call went.
- **Who sees what.** User and conversation ids are stored as salted fingerprints, with a salt only you hold. A cached answer is served only to calls made with the same provider credential.
- **Who can reach the gateway.** It listens on this machine only by default. Beyond that, each caller needs its own key, and the live bill needs a token.
- **What a runaway agent can spend.** Budgets and per-session, per-customer and per-hour limits, loop detection that can stop a run until a named person lets it go on, and a signed record of every stop.
- **Proof you can check without us.** Savings statements and certificates are signed with a key you hold. Anyone with your public key can verify them offline.
- **What happens if Thriftor breaks.** It fails open: your calls go straight to your main model, and a call is never paid for twice.

## This website

- No cookies, no analytics and no advertising trackers.
- Fonts, images and scripts are served from thriftor.ai itself, and each page's security policy lets only its own scripts run.
- The contact form sends to a Google Apps Script that saves to a Google Sheet inside our Google Workspace account. Before saving, it checks that your email's domain can receive mail, using Google's public DNS. Your full address is not sent for that check.
- Our [privacy page](../privacy.html) covers what we do with what you send.

## Who else touches data

| Who | For what | What they get |
| --- | --- | --- |
| GitHub (GitHub Pages) | Hosting this website | Your IP address and the pages you request, as with any web host. |
| Google (Workspace, Apps Script, Calendar) | The contact form, our email, and the booking page | What you type into the form or the booking page. |
| Google Public DNS | Checking an email domain when you send the form | The part of your address after the @. |
| OpenAI | Drafting a reply to a request sent through the form | What you wrote in the form. A person reads every reply before it is sent. |
| Anthropic | Research about companies we may write to | Public information about those companies. |
| Amazon Web Services | Our own private server, which runs the software above | The same data, on a server with no inbound ports. |

None of these receive anything from the Thriftor software running in your environment.

## What we haven't done yet

- **No SOC 2.** We don't have a report yet. Because we hold so little of your data, we'd rather answer your security questionnaire directly, and we're glad to walk through our setup with your team.
- **No independent penetration test yet.** We review our own code and run automated tests before every release, but an outside firm has not tested Thriftor. If your review requires one, tell us.
- **No public bug bounty.** We do take reports, below.

## Report a vulnerability

Email sayed@thriftor.ai. Our contact details are also in [security.txt](../.well-known/security.txt). Please give us a reasonable time to fix a problem before you publish it, and don't test against anyone else's systems. We'll tell you what we found and when it's fixed.
