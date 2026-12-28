# The extras task: Google, follow-ups and interview prep

Runs every few hours on its own (README, step 7d), so the hourly run doesn't hold up new jobs for it. It can run while
an hourly run or a fast check is going. Nothing here is sent: drafts wait on the dashboard for the user.

Work in the jobradar folder and run every `./jr` command there. The ground rules in `prompts/scheduled_run.md` apply.
If a command prints "database is locked", wait 30 seconds and run it again, up to 3 times.

1. **Google for Jobs:** step 3c of `prompts/scheduled_run.md`. Skip that section's check for this task. The next fast
   check or hourly run scores what it finds.
2. **Follow-ups, referral asks and interview prep:** step 4c of `prompts/scheduled_run.md`, again without its check for
   this task. Write up to 2 interview briefs in one run, soonest interview first. If `./jr packet-context` or a job's
   folder shows another session working on it, leave it.
3. If step 2 saved anything, update the dashboard (step 5 there) and send the alert (step 5b there).
4. End with 1–3 lines: the Google sweep's listings and new jobs (or why it was skipped), the drafts and briefs written,
   and anything that failed.
