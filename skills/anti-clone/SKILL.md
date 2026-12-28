---
name: anti-clone
description: >-
  Makes your apps harder to copy, using the 15-point anti-clone checklist: business
  logic, paid checks and AI prompts on the server, no secret keys in the front end,
  no source maps, sign-in on every API route, rate limits and row caps, nothing
  unreleased shipped, no debug output, no public API docs, terms of service, a
  copyright notice, dated commits and a trademark search. Audits your repo with a
  scanner, fixes what fails, then runs the rebuild test on a fresh AI agent. Use
  when the user says "anti-clone", "clone check", "someone copied my app", "stop
  people cloning", "protect my app", "rebuild test", "scraping", or "vibe-coded app".
argument-hint: "[path to the app repo]"
---

# anti-clone

Nothing makes an app impossible to copy. Anyone who can load your site can see its
screens, and a coding agent can rebuild a lot of what it sees. What you can do is
make copying slow, and keep the valuable parts (the logic, the data, the prompts,
the keys, the paid features) where a browser cannot read them. Say this to the user
in one line first, so nobody leaves thinking the app is uncopyable.

## Step 1: find the app

Use the path in the argument, or the current directory. Find what ships to the
browser (the front end and its build output), the API routes or serverless
functions, the build config, where plans and prices are decided, and where AI
prompts are sent. Keep a short list in `anti-clone/audit.md`. Do not commit
`anti-clone/` to a public repo: it lists your weak points.

## Step 2: run the scanner

```bash
python3 ${CLAUDE_SKILL_DIR}/clone_check.py <repo> --out anti-clone/scan.md --json anti-clone/scan.json
```

It checks what can be seen from files: keys in shipped code, source maps, debug
output, sign-in on routes, rate-limit and row-cap signs, terms, copyright and git
history. It prints where it found something, never the secret itself. Build the app
first if you want the build output checked.

- **PASS**: nothing was found. It does not mean the control is right.
- **FAIL**: a clear gap. Fix it.
- **REVIEW**: a heuristic hit. Read the locations and decide.
- **MANUAL**: only a person can check it.

## Step 3: the 15 points

| # | Point | Passes when | Scanner |
|---|---|---|---|
| 1 | Business logic on the server | Pricing, scoring and the rules that make the product work run in API code. The browser shows results only. | MANUAL |
| 2 | Paid checks on the server | The server decides who has a plan, from the database or a verified payment webhook. A flag in the browser changes nothing. | REVIEW if the client reads plan flags |
| 3 | AI prompts on the server | System prompts, rubrics and examples never reach the browser. The client sends the user's input; the server adds the prompt. | REVIEW if prompt text is in client code |
| 4 | No keys in the front end | Only publishable keys ship. Secret, service-role and private tokens exist only in server environment variables. | FAIL on key-shaped strings or secret-named public env vars |
| 5 | Source maps off | No `.map` files in the deployed output, and the build does not switch maps on. | FAIL on maps or map config |
| 6 | Sign-in on every API route | Each route checks the session, except the few public ones you chose on purpose. | REVIEW for routes with no sign-in check |
| 7 | Rate limits | Expensive and public routes limit requests per user and per IP, and return 429 when over. | FAIL if no rate limiting in server code |
| 8 | Row caps | Every list query has a limit, so one request cannot dump a whole table. | REVIEW for queries with no visible cap |
| 9 | Nothing unreleased in the shipped code | Admin panels, beta screens and internal tools sit behind server checks or are not in the build. | REVIEW on admin, beta or internal names in client code |
| 10 | No console logs or debug code shipped | Nothing logs user data, tokens or debug output into the build. | REVIEW on console and debugger calls |
| 11 | Internal API docs not published | Swagger, OpenAPI and internal notes are not served publicly unless you chose that. | REVIEW on docs names |
| 12 | Terms of service | Published terms say what people may not do: scrape, resell, copy the code or design. | FAIL if none found |
| 13 | Copyright notice | The site footer and the code's license or headers name the owner and the year. | FAIL if none found |
| 14 | Dated commits | The repo has real history with dates, and a private remote holds a copy. | FAIL if not git; REVIEW if no remote |
| 15 | Trademark searched | The app name was checked in trademark registers, app stores, company registers, and domain and handle searches, before launch. | MANUAL |

For each MANUAL point, ask the user a direct question and record the answer in
`anti-clone/audit.md`. Do not mark it PASS on their behalf.

## Step 4: fix what fails

For each FAIL or REVIEW hit, decide whether it is a real problem. Then make the
smallest fix that moves the logic, key, check or limit to the server.

- Keep the product working. After you change sign-in, paid checks or routes, test
  the signed-out path, the free path and the paid path.
- Never change prices, plan rules or the free tier without asking the user first.
- Do not add fake data, honeypot endpoints or decoys to trip scrapers. Decoys only
  slow scrapers down, and they can confuse your real users.
- If a secret reached the front end, rotate it. Removing it from the code is not
  enough, because it was already served to browsers.
- Terms, copyright and trademark: draft or check the wording, and say a lawyer
  should look before launch. This is not legal advice. Copyright exists once the
  work is made; the notice tells people who owns it and registers nothing. Trademark
  rights come from registration or use, so search before you name the app.

Then run the scanner again and compare.

## Step 5: the rebuild test

The scanner cannot tell whether the app is hard to rebuild. Test that by hand:

1. Open a fresh AI agent session with no access to this repo, its history or its
   logins. Give it only the live URL of your own app.
2. Ask it to rebuild the core feature as a working copy. Set a time limit and keep
   it the same for every run.
3. Repeat at least three times, so one lucky run does not decide the result.
4. For each run, record whether it reproduced the core feature, which parts it could
   not get (logic, prompts, data), and anything it should not have been able to see.
5. Turn each gap into a fix from Step 4, then run the test again.

Only test your own app. Never run this against someone else's site.

## Step 6: report

Write `anti-clone/report.md` with:

- The score: how many of the 15 points pass, counting automatic PASS plus the MANUAL
  points the user has confirmed. Say which are still open.
- Each point: status, what was changed, what still fails, and who must confirm it.
- The rebuild test: how many runs, what was rebuilt, what was not.
- The next check: re-run the scanner and the rebuild test whenever you change
  sign-in, pricing, AI prompts or add an API route.

Give the user the score in one line at the end of your reply. Keep the report out of
public repos.
