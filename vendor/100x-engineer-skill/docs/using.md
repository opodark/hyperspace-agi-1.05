# Using 100x

More on a normal run, a night away and the report page. Back to the [README](../README.md).

## Try it

```text
/100x the coupon on the cart page adds money instead of taking it off
/100x add dark mode to my settings page
/100x an idle game about running a lighthouse. phone first.
/100x-cook a booking app for my barbershop
/100x-mockup a tip splitter with big buttons
/100x-solo a habit tracker with streaks
/100x-overnight 3 versions of a farming game, for 8 hours, max 3 subagents
/100x-report
/100x-status
```

`/100x` sizes the job first.

- **A fix.** It shows the bug on the old code, fixes the cause, and shows the same steps working. No judge and no pipeline.
- **A feature.** It builds one thing the way your project already does things, uses it like a user would, and gets one look from a second model.
- **An app.** The full run: a prompt, the riskiest part first, polish, one careful test, the judge and a report page.

A fix and a feature end with a receipt you can paste into a pull request. `100x proof` ran each command in it, so "works" is something that happened. Pictures are the agent's own, and the receipt says so. It also lists what was not checked. The files are in `.100x/proof/`, which git ignores.

`/100x-cook` is for the finished product. It takes one sentence, writes down what a product of that kind needs ([the list](../skills/100x/references/product.md)), builds that, tries it from an empty folder, and keeps fixing until a fresh judge says it is ready to ship. It stops when it is done. It also stops after three ship tests in a row that bring nothing better, at 15 rounds, or at a time limit you gave, and then it says what is missing. Nothing goes live unless you say so. It can take hours and a good part of a plan, and it has not been timed or compared with anything yet.

A full run can take hours. Most of it is building and checking, with one or two looks by another model at the end. A grind and an overnight run add polish passes and judge rounds, each another model at work. `/100x-mockup` is the fast way: about fifteen minutes, and no judge looks at it. `100x helper run` writes each helper's tokens to `.100x/helpers.jsonl`, and `100x status` adds them up and says when a helper reported none. A helper started another way is not counted. The caps are time (`for 10 hours`), polish passes (`polish.passes`), parallel helpers (`max 3 subagents`) and, when you set it, tokens (`budget.tokens`). Past those, the limit is your app's own, so set it before a long run.

For a run where nobody else may touch the work, call `/100x-solo`. It is the same pipeline in one chat: no subagents, no helpers, no second model. Every look another model would give, the model in this chat gives its own work instead, in writing and from another chair. It writes down what could be wrong before it checks, names the command or screenshot that shows each one, and looks again when it finds nothing. `100x finish` refuses a solo run with a missing challenge, a round or loop without its list, or any helper in the log. It is weaker than a second model, because a model cannot see all of its own blind spots, so the report and the card say "solo run, no other model looked". `100x solo check` lists what a run still owes.

For a night, call `/100x-overnight`. One brief runs unattended in this thread. Several briefs run as children, at most as many at once as `max N subagents` allows, 1 by default. The rest queue.

To make it work for a set time, say so: "work for 10 hours", "work for 2 days", "until 6am". The run then uses all of it. `100x finish` refuses until the work time is over, and the time goes to rounds of testing and polish, each with one question and a before and after, and a judge in every round. The watchdog nudges the thread if it stops early. `100x clock stop "<reason>"` is the only way out, and the report shows it.

When you come back, call `/100x-report`. The agent prints the ranking and opens the report page. Each run gets a line on what it is, and a run the judge held back lists the judge's reasons, with what became of each. Runs that have begun and not finished are listed under the ranking, with where each stands and the line that picks it up, and one nobody has touched for 90 minutes is marked idle. A page opened from a file cannot start anything, so there a card copies the command that runs its prototype. The page the agent serves has a Run button. It starts a prototype's dev server, opens it, and has a Stop button. A command line tool has no address to open, so its card still copies the command and says so. If an older gallery server is still running, the same command restarts it so you get the new page, and says what to stop first when a prototype is running in it. If something else already answers at a prototype's address, the card says it did not start the run and opens nothing, and a link opens that address anyway for when you know it is the one. A run whose record is damaged is left out, and the page says how many.

## Long runs and context

A run that fills its context window gets slower and worse before it stops. 100x hands off at a safe point: the end of a stage, a closed judge round, an answered polish pass or a logged fill round. At every such boundary the thread runs `100x handoff check`. With nothing set, it prints one line and the run carries on.

Two settings or one phrase can stop the run at the next boundary:

- `100x config set context.handoffAfter 4 --local` hands off after four boundaries. It needs no reading of the context window.
- `100x config set context.handoffAt 300000 --local` hands off when the thread passes a real context reading at or above that many tokens. Most apps do not give their model a usable reading, so in most apps this setting cannot fire; what is known per app is in the app reference. Passing no number is normal.
- Saying "hand off", "fresh session" or "context is full" to the agent runs `100x handoff request` and stops at the next boundary, even mid-stage the thread finishes the current step first. `--cancel` removes the request.

When a handoff fires, the thread writes `.100x/HANDOFF.md` (what changed, the first action, what failed), closes the boundary with `100x handoff done`, and stops. That is a clean stop, not a reset of the thread: open a new session in the same folder and call `/100x-continue` there. Its first step runs `100x handoff resume`, which prints the note, archives it and logs the resume. A night with a night parent opens the fresh child itself. An attended run with a running clock and no night parent does not hand off on a threshold, so overnight work is not stranded; an explicit request still hands off.

At the window, `/100x-report` lists a stopped run as waiting for a fresh session, not as still being built.

## How 100x talks

Every mode answers in the same short shape: the result on line 1, one idea per line, and one question last with a guess attached. Nothing is dropped to get there. Errors, numbers and commands stay, and anything risky is written out in full. Say `more` and the agent gives that answer in full, or `shorter` and the next ones come at half the length. The final message that `100x finish` prints has the same shape, with the verdict alone on its first line. It ends with one closing line that says which mode ran, who worked and a light, such as `100x-solo: single agent enforced; 80% Sonnet-med, 20% Sonnet-max. green light, self-judged`. The agent writes the middle words, and `100x finish` works out the mode and the light from the run. For a slower talk, one question at a time, call `/100x-adhd`. The rules are in [`skills/100x/references/voice.md`](../skills/100x/references/voice.md).

## The helper skill

`unslop-text` is part of the workflow, not an extra. It keeps its own repository, docs and tests. 100x ships a pinned copy in `vendor/`, unchanged, so a fresh install works with no network, and runs it as `100x text`.

- `100x text lint` checks the words. `100x shots` saves every string a screen showed, so the polish passes and the fill rounds lint what a person reads and not the source code. `100x validate --prose` runs the same lint over this skill's own files.

`unslop-design` is a separate skill in [its own repository](https://github.com/DeadInternetStudios/unslop-design). 100x does not ship it or run it. Install it from there if you want it.

After the helper skill changes, run `node scripts/vendor-companions.mjs` to pin its new commit. `--check` says whether `vendor/` still matches `vendor/companions.json`.
