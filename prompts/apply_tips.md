# Form tips by applicant system

What filling real applications with the Chrome DevTools tools (`mcp__chrome-devtools__*`) has taught so far. Each
tip cost a failed field or a lost form once. Add to it when a site surprises you.

## Chrome DevTools tools
- Every tool takes a `pageId`; `new_page` returns the page list with ids. Work only in pages you opened.
- `take_snapshot` with `filePath` only writes inside the server's `--workspace` folder (the applications folder).
  Write a hidden `.snap.txt` into the job's folder, grep it, then delete it. Re-snapshot after a file upload: uids shift.
- `upload_file` on the button that opens the file chooser works directly, including LinkedIn Easy Apply.
- `Meta+A` doesn't select text. To replace a value: `el.focus(); el.select()` in `evaluate_script`, then `type_text`.
- `fill` / `fill_form` sometimes shows the value but the page's framework ignores it, so it fails validation as
  empty (Greenhouse's new UI, Ashby textareas, salary inputs). Click the field, `select()` it, then `type_text`.
- A hidden checkbox can't be clicked; click its label text.
- Avoid `wait_for` on long pages such as Easy Apply's résumé step: it returns the whole snapshot.

## Greenhouse
- A job page that redirects to the company's own site can be filled at
  `https://job-boards.greenhouse.io/embed/job_app?for=<board>&token=<job id>`.
- Questions before opening: `boards-api.greenhouse.io/v1/boards/<board>/jobs/<id>?questions=true`.
- Dropdowns are react-select: a real click on the combobox, then a JS `.click()` on the visible `[role=option]`.
  The phone-country list is always in the DOM, so pick only visible options (offsetParent set, height > 0).
- Open and pick one dropdown at a time (click its uid, pick, check it closed). Queued clicks land on open menus and pick
  wrong options. JS mouse or key events don't open them.
- "Please identify your race" appears only after Hispanic/Latino = No.
- Invisible reCAPTCHA usually passes on its own. An image challenge is the user's.

## Ashby
- Fields before opening: POST `jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting` with
  `organizationHostedJobsPageName` and `jobPostingId`. It misses some live-page fields (SMS radios, consent boxes).
- Press Yes/No buttons and Submit with JS `.click()`: a real click can land on the sticky company logo and leave.
- Long textareas: focus, select, `type_text` (see above).

## Lever
- The location box needs a typed value, then mousedown/click on `.dropdown-location`.
- Uploading the résumé auto-fills name, phone, company and location from it. Check the location afterward: it may
  pick the résumé's city, not the home town.
- After the résumé re-renders the form, uids go stale. Set custom fields by label in JS (native setter + `input`
  and `change` events). URLs are `urls[LinkedIn]`, `urls[Portfolio]`, `urls[Other]`; EEO selects are
  `eeo[gender]`, `eeo[race]`, `eeo[veteran]`.
- Typed signatures and initials certifying the user personally completed the form are the user's.
- Submit often shows an hCaptcha puzzle: that's the user's.

## SmartRecruiters
- Fields are web components with shadow roots (`spl-autocomplete`, `spl-textarea`, `spl-date-field`). Search
  through shadow roots in JS to reach the inner input.
- Autocomplete fields (job title, company, school) clear on blur unless a suggestion is picked: set the inner input
  with the native setter and a composed `InputEvent`, wait ~2 s, then dispatch pointer and mouse events on the
  visible option.
- Date pickers: click the From/To box, click the "Year" spinbutton, press ArrowDown once per year (separate
  `press_key` calls), then click the day cell in JS. A uid click on the cell fails after a year change.
- The "Add" button for a new experience sometimes needs a second click; scroll to the top first.
- A slider check can appear on résumé upload (the user's). If "Cannot upload resume" shows after it, delete the
  file and upload it again.

## Oracle Recruiting (CX)
- Address: type the ZIP, then mousedown/mouseup/click the matching `[role=row]`. That fills City and County.
  Picking a State afterward clears City and ZIP, so leave State alone when it isn't required.
- Radios: click the label. Pill buttons (`.cx-select-pill-section`) need a JS `.click()`.
- Experience, language and education open inline forms with their own ADD buttons; save each before the next.
- Picking Yes on travel questions adds frequency dropdowns (25% to 100%); ask the user.
- The SUBMIT shown on step 1 of 4 submits the whole application.
- **Forms at `/job/<id>/apply/email`:** no account and no emailed code; an email address opens the form.
  The résumé import invents months for year-only jobs and a certificate number ("CRS-0"): remove or clear them. PMP isn't
  on its certificate list, and the "Other Certification" box only takes a URL. New language rows default to Translate and Teach = Yes.
  Picking a source opens a required "Specific Source?" list (LinkedIn is on it), and the imported education row needs its
  Degree picked ("Bachelors"); neither shows as missing until Submit.

## viRecruit (law firms)
- Flow: email address, emailed link (the user's), Parse Resume, then one My Profile page of sections, each with
  its own Update link that opens an edit form. Set values in JS and click the form's Update button.
- The résumé parser guesses: check the education row (it may invent a graduation date) and each employer name.
- Add the cover letter through "Update Documents" with TYPE Letter.
- SUBMIT APPLICATION leads to a self-identification page; its CONTINUE is the real submit.

## LinkedIn Easy Apply
- The modal isn't reachable by `querySelector`; use snapshot uids.
- Work entries need a City. Education years can't be cleared once edited.
- The privacy checkbox needs a click on its "I consent" label. Leave "Follow <company>" unticked.
- "We couldn't submit your application" can be wrong (seen Dec 2026). Don't click Submit again: reload the job page and
  look for "Application submitted" first.
- Years questions take one number only. Click a radio's "Yes"/"No" text, not the radio itself.

## Others with no account
- **Pinpoint:** react-select; a JS ArrowDown keydown on the input, then mousedown/mouseup/click on the option.
  Radios: use the radio's uid, not its text's.
- **Gem:** "We couldn't verify your submission" after a CAPTCHA: reload, refill, "Apply without saving".
- **Dayforce:** choose "Apply without an Account". antd selects open with a real click.
- **SilkRoad:** the form is at `/careers/Apply/MultiForm/<id>`.
- **Workday as a guest:** some tenants let you apply without signing in and offer an optional password box at the
  end. Leave that box empty.
- **Workday work history can drop rows on save (seen Dec 2026):** after Save and Continue on My Experience, some
  work-experience rows vanished. Always check the Review page lists every job. If rows are missing, go Back, add only
  the missing ones, and save through to Review again. Typing dates into the month box after focusing it with JS works;
  clicking the spinbutton directly does not. Fill Role Description boxes with real typing (`fill_form`), not a JS
  value setter, or they save empty.
- **Workday Save and Continue after a textarea:** the first click often only blurs the field and the page stays put.
  Read the step name afterward and click again if it hasn't moved.
- **Workday résumé upload may not fill work history:** add one row per job from `work_history_for_forms` in
  profile.yaml. Skills pickers toggle items on Enter, so add one skill, check the field, then move on.

## Eightfold
- The résumé upload opens a "Candidate Privacy" modal (I ACKNOWLEDGE / CANCEL) that is easy to miss; nothing
  uploads or parses until it's acknowledged. `upload_file` on the "Select file" button works once per page load;
  after that, reveal the hidden `input[type=file]` (display:block, an aria-label) and upload to its uid.
- After the upload, name, email, phone, country, state and city fill from the résumé. Dropdowns are listboxes:
  a JS `.click()` on the combobox, then on the visible `[role=option]`.

## Rippling
- Upload the résumé first: it fills name, email, phone, company and location. The cover letter is a second upload.
- A long-answer box filled in one go can look full but count as empty ("0/1000 ... This field is required"). Clear it
  with the native value setter plus an `input` event, focus it and type the text with `type_text`. Check the
  counter matches before Apply.
- Single-selects open on a real click (uid), then pick the `[role=option]`. "If yes, add a comment" boxes open from the
  "Add comment" button under that question.
- Apply stays disabled until the last field loses focus. Click a heading first.

## Avature
- The résumé upload may need no account, but Continue can lead to a Register page with a required
  password, so it's an account job. The parser prefills work history and a long Skills list; both need checking
  (it can give a job the wrong start year and add skills that aren't on the résumé).

## UKG (rec.pro.ukg.net, ultipro.com)
- Needs the user's sign-in. Upload the résumé first: it pre-fills, then "Save and continue" (not the submit) opens the questions.
- The parser puts keywords in Address 1 and 2, ends the current job this month, invents months for older jobs and guesses skill
  levels. Fix the address, blank the "To" date, remove any row with invented dates and set every skill to Not Specified.
- Behaviors and Motivations: the options have blank values, so `fill` or setting `value` adds the first one. Set
  `selectedIndex` by option text in JS, fire `change`, then click Add.
- Each document has a type list: the cover letter arrives as "Resume". Race appears only after Not Hispanic/Latino.
