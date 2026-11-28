# Job Radar

A personal job-search agent that runs inside [Claude Code](https://claude.com/claude-code). Every hour it collects
new job postings, drops the ones that can't fit, and has Claude score the rest against your real background, from
each job's full description. Strong fits show up on a private dashboard where you click Apply, Maybe or Skip. For
the jobs you pick, it drafts a tailored résumé and cover letter that may only use facts you've written down. After
you apply, it tracks replies in your Gmail and drafts follow-ups, referral asks and interview prep for you to send.

It was built by one job seeker for their own search, then made configurable so others can use it. Expect to
spend an afternoon on setup, mostly writing down your own background and rules.

## What it does

- **Collects jobs** from LinkedIn, Indeed and Glassdoor alert emails in your Gmail, LinkedIn's public job search,
  the job boards of companies you list (Greenhouse, Lever, Ashby, SmartRecruiters, Gem, Workable), and Google for
  Jobs (read in your own Chrome).
- **Filters for free**, before Claude sees anything: title words, pay floor, location and remote checks, posting
  age, staffing firms and aggregators, duplicates and reposts of jobs you've already applied to.
- **Scores with Claude** from the full description, read where the employer posted it when Job Radar can find it
  (its own job board or Workday careers site), else from LinkedIn's public page: hard filters, required versus
  preferred gaps, a 0–100 fit score, and for the best ones a research brief (company news, ratings, pay, whether the
  posting is live).
- **Shows a dashboard**, a private claude.ai page, with your Apply / Maybe / Skip choices synced back each hour.
  You can also talk with Claude from its Chat tab, about one job, a résumé or the whole search. With dashboard chat
  on, Claude answers within minutes and then live while you talk; otherwise the next hourly run answers.
- **Builds application packets**: a résumé and cover letter cloned from your own Word master résumé (same fonts and
  layout), with three checks. A claim check rejects any number or claim that isn't in your truth file or master
  résumé. Numbers must match in value and unit ("37%" isn't backed by "375 contributors"), and a cover letter may
  also quote the posting's own numbers, like its travel percentage. Writing lints catch the usual problems. An ATS audit reads the PDF's text layer, which is what screening
  software sees.
- **Fills applications** in Chrome when you ask, stopping for anything only you should do. Optionally, an apply
  task submits your Apply picks on its own where the site needs no account, and leaves anything else for you.
- **Follows through**: reads application, rejection and interview emails, drafts follow-up notes and referral asks
  (never sent for you), writes interview prep briefs, and can send a phone alert when something needs you.

## What it never does

- Send a message, email or connection request for you. Drafts wait on the dashboard with a Copy button.
- Enter a password, create an account, or get past a CAPTCHA or an emailed code. It stops and asks you.
- Enter a Social Security number, date of birth, bank details or government ID.
- Claim anything about you that isn't in `config/truth.md` or your master résumé.
- Change Gmail beyond marking processed job alerts as read, and labeling or archiving them if you turn that on.

## Requirements

- **macOS.** Your Gmail app password lives in the Keychain, and PDFs are exported through Microsoft Word.
- **Python 3.10 or newer** ([python.org](https://www.python.org/downloads/macos/)) and **Node.js**
  ([nodejs.org](https://nodejs.org/), for the Chrome connector).
- **Claude Code**, in the Claude desktop app for scheduled tasks, artifacts and phone notifications.
- **Claude features beyond chat:** scheduled tasks, private claude.ai pages (artifacts) that can keep a small
  database (the dashboard stores your clicks there) and phone notifications. Not every plan or account has all
  of them, so check yours before you start.
- **Enough Claude usage.** Each run has Claude read and score new job descriptions and write research briefs,
  and the example schedule runs 16 times a day. Start with a few searches and watch your usage for the first
  days.
- **A Gmail inbox** that receives your job alerts, with 2-Step Verification on so you can make an app password.
- **Microsoft Word for Mac**, for PDFs and page counts. Without it, packets stop at Word files.
- Optional: the **Claude in Chrome** extension (Google for Jobs and filling applications), and the **Indeed**
  connector in Claude (company ratings and salary data).

## Install

Job Radar is a Claude Code plugin. The plugin holds the code; your own files live in a **workspace**, a folder
you choose, such as `Documents/Job Search`.

1. **Add the plugin.** In the Claude desktop app's Code tab (or Claude Code in a terminal), send:
   ```
   /plugin install jobradar --marketplace Raleigh17-1973/jobradar
   ```
   If that says the marketplace can't be found, add it first with `/plugin marketplace add Raleigh17-1973/jobradar`,
   then `/plugin install jobradar@jobradar`. No GitHub SSH key? Set `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1` first, or
   installs and updates fail.
2. **Make your workspace.** Create an empty folder and start a new Code session in it. Accept the prompt to trust
   the folder: Job Radar's approval rules there only apply once you do.
3. **Say "set up Job Radar".** Claude creates the workspace's files (`jobradar init`), interviews you about your
   background and preferences, drafts your files for you to approve, publishes your dashboard and creates the
   scheduled tasks. The steps only you can do (a Gmail app password, job alerts, Chrome) are below, and setup walks
   you through them.

To update, use `/plugin` (Marketplaces, then turn on auto-update for this one) or run
`claude plugin update jobradar@jobradar`. Your workspace is never touched by an update. Uninstalling doesn't delete
it either.

The rest of this section is what setup walks you through, step by step. `./jr doctor`, run in your workspace at any
point, checks each step, only reads, and says exactly what's left to fix.

**From a git checkout instead (for changing the code):** clone the repo, make a virtual environment
(`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`) and run `./jr init` in the checkout. Its own
folder is then your workspace, and the git-ignored `config/`, `data/`, `master/` and `applications/` hold your files.

## Setup

### 1. The plugin and your workspace
See Install above. `jobradar init` (setup runs it) copies everything in `config/examples/` into your workspace's
`config/`, puts a sample master résumé in `master/`, adds `./jr` and the approval rules in `.claude/settings.json`,
and creates the database.

### 2. Check your progress

Then run `./jr doctor` at any point in setup. It checks each step, only reads, and says exactly what's left to fix.

### 3. Connect Gmail
1. In your Google account, create an app password (Security → 2-Step Verification → App passwords).
2. Put your address in `config/settings.yaml` under `gmail.address`.
3. Store the app password in the Keychain (it prompts for it):
   ```bash
   security add-generic-password -a "you@gmail.com" -s "job-radar-gmail" -w
   ```
4. Check it works. This only reads: it counts alert emails by sender.
   ```bash
   ./jr check
   ```
Set up job alerts on LinkedIn, Indeed and Glassdoor for your target titles if you haven't already.

### 4. Describe yourself
These files are the heart of it. Claude scores and writes only from them.

**The quick way:** in a Code session in your workspace, say "set up Job Radar" (the plugin's setup skill, which
follows `prompts/setup.md`; in a git checkout, ask Claude to follow that file). Claude reads your résumé and LinkedIn profile, asks about what they leave out, drafts each
file below for you to approve and puts your résumé into the master layout. It never writes your truth file
without your yes. Or fill in the files yourself:

| File | What goes in it |
|---|---|
| `config/truth.md` | Every fact a résumé, letter or answer may use: roles, outcomes, numbers, tools, credentials, and what never to claim. |
| `master/Master Resume.docx` | Your master résumé, in the layout below. Packets are cloned from it. |
| `config/candidate.md` | A one-page scoring view: your arc, where you win, what you lack, target level and pay. |
| `config/preferences.yaml` | Home area, titles, pay floor, commute and travel rules, companies and agencies to drop. |
| `config/profile.yaml` | Standard form answers: contact details, work authorization, salary answer, EEO choices. |
| `config/my_rules.md` | Your own rules on top of the prompts' general ones. Add one every time Claude gets something wrong. |
| `config/settings.yaml` | Searches, file paths, your résumé's role keys and the never-claim terms every draft is checked for. |
| `config/watchlist.yaml` | Companies whose own job boards to read (`./jr watch-find "Company"` finds them). |
| `config/vc_boards.yaml` | Venture firms' portfolio job boards on Getro, each covering every startup a firm funded (`./jr vc-find jobs.example.com` checks one). |
| `config/history.yaml`, `config/contacts.yaml` | Past applications and agency submissions, and people you know at companies. |

**The master résumé layout.** `radar/packet.py` reads the Word file by its structure, so start from the sample
`config/examples/Master Resume.docx` and keep its shape:
- The first four paragraphs are your name, a title line, a keywords line and a contact line.
- Section headings are bold, in the color 1F3864, and named Summary, Experience, Skills and Education.
- In Experience, each role starts with a bold line holding the title, a tab, then the dates. The next line is the
  company, then an optional one-line intro, then bulleted lines (Word's numbered or bulleted list). A bullet can
  start with a bold label ("Delivery: ").
- Each Skills line is a bold label followed by the skills.
- List one key per role in `settings.yaml` → `resume.role_keys`, top to bottom. Put the bit of the contact line a
  draft may swap out (for "(remote)", say) in `resume.location_text`.

Your fonts, colors and links carry over to every packet.

### 5. Publish your dashboard
Setup does this with your OK. To do it yourself, open a Code session in your workspace and ask (the page is
`dashboard/index.html` in the plugin's folder, or in your checkout):

> Publish `dashboard/index.html` as a private artifact called Job Radar, with the capabilities
> `{"db": {"rules": [{"path": "messages", "read": "view", "write": "owner"}, {"path": "replies", "read": "view", "write": "owner"}, {"path": "approvals", "read": "view", "write": "owner"}, {"path": "chat", "read": "view", "write": "owner"}]}}`,
> and put its link in `config/settings.yaml` as `dashboard_url`.

The rules mean only you can send Claude messages, approve facts or post as Claude from the page, even if you share
it with someone later. Runs treat your messages as requests and your approvals as your OK, so nobody else should be
able to write them. (Claude's replies are written as you, which is why `replies` and `chat` are owner-only too.)

### 6. Chrome (optional)
For Google for Jobs and form filling, install the Claude in Chrome extension. The Google sweep saves its results as
downloads in `~/Downloads/jr_google_*.json`, so allow automatic downloads for google.com when Chrome asks.

The apply task fills forms with the Chrome DevTools MCP server, in **Job Radar Chrome**: a separate Chrome profile
started with a fixed debugging port (`job_radar_chrome` in settings.yaml, radar/chrome.py). Your main Chrome asks
you to Allow every new DevTools connection, and each Claude session makes its own, so unattended runs would stall
there. Job Radar Chrome connects without asking. The trade: while it's open, any program on your Mac can control
it, so keep email, banking and other personal accounts out of it. Start it with `./jr chrome-up` (runs do this
themselves), then add the MCP server:

```
claude mcp add-json chrome-devtools '{"type":"stdio","command":"npx","args":["-y","chrome-devtools-mcp@1.12.0",
  "--browserUrl","http://127.0.0.1:9333","--no-usage-statistics"]}' -s user
```

Use the port from settings.yaml. Don't use 9222: your main Chrome listens there when remote debugging is turned on
in `chrome://inspect`.

### 7. The hourly run
Setup offers to create this task. To create it yourself, add a scheduled task in the Claude desktop app with your
workspace as its folder, running hourly during the day (for example `30 6-21 * * *`), with the prompt "Run Job
Radar's hourly run: use the jobradar:hourly-run skill, in this folder." (From a git checkout, use
`prompts/hourly_task.md` with your folder's path filled in.) Run it once by hand and read its summary.

**One run at a time.** The task starts a new run every hour even if the last one is still going, and the first run
of the day can take more than an hour. So each run first takes a lock (`./jr run-start`). If the last run isn't done,
the new one waits for it, then gives up after about 45 minutes, and the next hour's run catches up. A lock left by a
run that stopped without releasing it clears itself after 3 hours. To clear it sooner, delete `data/run.lock`.

**Approvals.** A scheduled run has no one to click Allow, so anything that asks for approval stalls it. The repo's
`.claude/settings.json` pre-approves what the runs need: Job Radar's own commands (`./jr`), writing in `data/` and
`applications/`, web search, the artifact and Chrome tools and the phone alert. It also makes every edit to your
truth file ask you first, and stops Claude from reading the Keychain (Job Radar reads your Gmail password itself).
For it to apply, the scheduled task's folder must be your workspace, and you must have trusted that folder once
(Claude asks the first time you open a session there). Then run the task once by hand while you watch, and approve
anything else it asks for, such as the Indeed connector. Those approvals save to `.claude/settings.local.json`. If
your packets folder is outside the workspace, add an `Edit(...)` rule for it there.

Claude's tool names change between app versions. The prompts give the names known so far as examples, and step 1
of `prompts/scheduled_run.md` lists both sets of dashboard tools seen to date. If a run reports a dashboard or
notification tool missing, find what your version calls it (ask Claude Code which artifact tools it has) and add
that name to the prompt.

### 7b. The apply task (optional)
It submits the jobs you click Apply on, where the site needs no account or sign-in, using Google's
[Chrome DevTools MCP](https://github.com/ChromeDevTools/chrome-devtools-mcp) server connected to your own Chrome.
1. Read `prompts/auto_apply.md`. Then fill in the "Applying" rules in `config/my_rules.md`, and the salary and
   self-identification answers in `config/profile.yaml`.
2. Set `auto_apply: enabled: true` in `config/settings.yaml`.
3. Create a second scheduled task, with your workspace as its folder, that runs between the hourly runs (for
   example `15 7-22 * * *`), with this prompt: "Run Job Radar's apply task: use the jobradar:apply-queue skill, in
   this folder." (From a git checkout: "Run the Job Radar apply task: follow `<JOBRADAR>/prompts/auto_apply.md`
   exactly, working in `<JOBRADAR>`.")
4. Jobs it can't finish (a CAPTCHA, a question with no saved answer, an account step) are held for you and named
   in the phone alert. `./jr apply-held` lists them. After you've dealt with one, run `./jr apply-clear <id>`, or
   `./jr mark-applied <id>` if you submitted it yourself.

### 7c. Dashboard chat (optional)
Talk with Claude from the dashboard's Chat tab instead of Claude Code: ask for a résumé, read what Claude did and
didn't do, answer its questions and ask for changes, all from your phone.
1. Publish the dashboard with the four rules in step 5. If you published it before chat existed, ask Claude Code to
   republish `dashboard/index.html` to your `dashboard_url` with those capabilities.
2. Set `chat: enabled: true` in `config/settings.yaml`. `check_minutes` is how often Claude looks for a new message
   (each look uses a little of your Claude usage, even when nothing is waiting). `quiet_minutes` is how long it stays
   after the last message. The hourly run stops answering messages while chat is on.
3. Create a scheduled task with your workspace as its folder, the prompt "Run Job Radar's dashboard chat: use the
   jobradar:chat skill, in this folder." (from a git checkout: `prompts/chat_task.md`, path filled in), and a
   schedule matching `check_minutes` during your day, for example `*/10 7-21 * * *`. Run it once
   by hand after sending a test message, and approve anything it asks for (the Google Drive connector, edits in
   `config/`).

How it works: the first reply comes within `check_minutes`. Claude then checks every 20 seconds while you're
talking, less often as the chat goes quiet, and stops after `quiet_minutes`. The page shows whether Claude is there,
working on something, or last checked in a while ago (your computer has to be on and awake). Files, Word and PDF,
go to a Google Drive folder and show as links in the chat; without the Drive connector Claude gives you the path.

When Claude needs a fact your truth file doesn't have, it asks with an Approve button. Only your tap adds it, and
`./jr chat-approvals` writes it into `config/truth.md` exactly as shown, dated. Claude never edits the truth file
itself. Chat can't apply, send anything, enter passwords or codes, delete anything or commit; it tells you when
something needs you in Claude Code.

### 8. Day to day
- **Dashboard:** click Apply, Maybe or Skip. The next run picks up your clicks and builds packets for your
  Apply picks.
- **Chat:** "Message Claude" on a job card, or the Chat tab for the whole search. Ask a question ("why did this
  score 58?"), add what Claude didn't know ("this one is remote", "I know the hiring manager"), ask for a change
  ("stop showing me staffing firms") or, with dashboard chat on, for a résumé or interview prep. Claude answers under
  your message and says what it changed (`prompts/chat.md`, or step 4d of `prompts/scheduled_run.md` without chat).
  From a message, Claude never applies or sends anything, and it adds to `config/truth.md` only what you approve.
- **Applying:** in Claude Code, ask "apply to Acme" (`prompts/apply.md`). Claude fills the form and stops before
  Submit, and for sign-ins and CAPTCHAs.
- **After you submit:** `./jr mark-applied <job_id> --salary "<number>"` (Claude runs it when it applied for you).
- **Your network (optional):** export your LinkedIn connections (Settings → Data privacy → Get a copy of your
  data → Connections) and run `./jr network-import Connections.csv`.

`./jr --help` lists every command, and `./jr doctor` rechecks your setup.

## Where your data lives

All of it stays on your computer, in places `.gitignore` keeps out of the repo:

| Path | What |
|---|---|
| `config/*.yaml`, `config/*.md` | Your settings, background, rules and form answers. |
| `data/` | The jobs database, dashboard decisions, fetched email samples and working files. |
| `master/` | Your master résumé (settings.yaml `paths` can point elsewhere). |
| `applications/` | One folder per packet. |

The dashboard is a private claude.ai artifact that only you can open unless you share it. Job data passes through
Claude as it scores and writes.

## Prompts

`prompts/` holds the instructions Claude follows. They're written for anyone and read your config. Your own rules
go in `config/my_rules.md`, which wins where it differs.

| Prompt | Used for |
|---|---|
| `setup.md` | Guided setup: Claude interviews you and drafts your config files and master résumé. |
| `scheduled_run.md` | The hourly run, step by step. |
| `score.md` | Scoring and research briefs. |
| `packet.md`, `package_rules.md` | Résumé, cover letter and answers. |
| `apply.md` | Filling an application in Chrome when you ask. |
| `auto_apply.md`, `apply_tips.md` | The optional apply task, and form tips by applicant system. |
| `followup.md`, `interview_prep.md` | Follow-ups, referral asks and interview briefs. |
| `google_jobs.md` | The Google for Jobs sweep. |
| `chat.md`, `chat_task.md` | Dashboard chat, and the prompt for its scheduled task. |

## Tests
```bash
.venv/bin/python -m unittest discover -s tests
```
The tests use `config/examples/` and the made-up person in the sample résumé, never your own config. The alert
emails in `tests/samples/` are real messages with personal details and tracking tokens removed. If you add one
(`./jr fetch-samples` saves recent alerts in `data/samples/`), scrub it the same way first.

## A note on site terms

Job Radar reads LinkedIn's public (logged-out) job pages, slowly and in small numbers, and reads Google for Jobs in
your own browser. LinkedIn's and Google's terms restrict automated access. Decide for yourself whether to use those
parts. To turn LinkedIn reading off, remove `linkedin_searches` from `config/settings.yaml`, set
`linkedin_status_check: false` and `remote_checks_per_run: 0` in `config/preferences.yaml`, and change
`--linkedin-limit 25` to `0` in step 3a of `prompts/scheduled_run.md`. The Google sweep runs only when Chrome is
connected, and never once you remove `google_jobs` from `config/settings.yaml`.

The apply task (off by default) fills in and submits applications on employers' own job sites and applicant
systems such as Workday or Greenhouse. Some of those sites' terms forbid automated submissions, and some employers
may not want applications sent by software. Check the terms of the sites you use it on, review what it submits
and keep `auto_apply: max_per_run` low.

## License

MIT. See [LICENSE](LICENSE).
