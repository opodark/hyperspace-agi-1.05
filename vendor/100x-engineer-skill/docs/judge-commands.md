# The judge as a command (author notes)

This page is not shipped in the plugin or the skill. It records the commands the author has tried. Run a development checkout only.

## The judge as a command

When `review.command` is set, `100x review-run` starts it in the background. It is set only in the global config, because a shell command in a project file would run for anyone who opens that project. The command reads its settings from environment variables. `X100_MODEL`, `X100_EFFORT`, `X100_TASK`, plus `X100_OPT_<ID>` for every other option. Empty ones are left out by the `${VAR:+...}` form below. The judge runs unattended, so nothing can answer an approval prompt. No template starts an app with its approvals off. Each one names the commands the judge may run in an allow rule, and, when the owner's own settings add no broader allow rule, the app refuses everything else. The judge reads the project, writes its findings and screenshots under `.100x/`, runs `100x shots` and `100x text lint`, and starts the project with its own run command. The rule covers only the test, build and lint scripts, so add the project's run command to it, spelled out: `Bash(npm run dev *)` for `npm run dev`. The judge still runs the owner's project code with the owner's permissions on the owner's machine. Use it on projects the owner wrote. For a project the owner cloned or was sent, judge through the app's own subagent tool instead, because that project's files are part of what the judge reads.

Write the command and the model together. `100x config set review.command '<command>' --global` and `100x config role review --model <id> [--option effort=<level>] --global`. A command wins over the app's own subagent tool, so a person who uses two apps clears it in one of them with `100x config unset review.command --global`.

### claude

Flags read from `claude --help`, and run against `claude` 2.1.332 with only the project's settings loaded for the test. It wrote a file under `.100x/` and refused one outside it. It ran 8 commands the rule names (`git status`, `git diff`, `git log`, `npm test`, `npm run build`, `100x text lint`, `100x shots`) and refused 8 it does not (`git push`, `git commit`, `100x doctor`, `100x install`, `100x browsers`, `npm run deploy`, `npm run build-and-ship`, `rm -rf`). A hook in the owner's own settings that rewrites shell commands can make a command miss its rule, and then the judge is refused it. No review has come back yet. The task goes before `--allowedTools`, which takes every word after it as a tool. `Edit(path)` rules limit where its file tools write. The rule names the two `100x` tools the judge's task offers, `shots` and `text lint`, and nothing else of `100x`: `install`, `browsers`, `helper` and `upstream` write outside the project or use the network, so they are refused. It allows `npm run` for `build` and `lint` only, because any other project script can deploy. The Bash commands the rule allows are not limited to `.100x/`. `git diff --output=<file>` writes where it is told, and `npm test` and the two scripts run the project's own code with the owner's permissions, which can write anywhere the owner can.

The rules add approvals to the ones in the owner's own settings. They do not take any away, and no template here asks the app to ignore the owner's settings: the owner's own hooks and deny rules stay in force for the judge. An allow rule in the owner's user-level settings or in the project's own `.claude/settings.json` that is broader than the listed commands widens the judge too, so the limits hold only when neither adds one. Narrowing the judge further is the owner's choice, made in their own settings, not a flag these templates add.

```sh
claude -p "$X100_TASK" ${X100_MODEL:+--model "$X100_MODEL"} ${X100_EFFORT:+--effort "$X100_EFFORT"} --allowedTools "Read,Glob,Grep,Edit(.100x/**),Bash(100x shots *),Bash(100x text lint *),Bash(git status *),Bash(git diff *),Bash(git log *),Bash(npm test *),Bash(npm run build *),Bash(npm run lint *)"
```

### cursor

The Cursor SDK, through `100x helper run`. Run end to end on the author's account with `muse-wonder-1.0` at max effort and 300k context. The helper wrote a file and answered, and the result named `muse-wonder-1.0` with those parameters. The same prompt on `composer-2.5` answered "Composer" and reported no reasoning tokens, and on Muse it answered "Muse Wonder" with reasoning tokens, so the model that was asked for is the model that ran. Local helpers have full access to the folder given and to the machine, the same trust as any command judge.

```sh
100x helper run ${X100_MODEL:+--model "$X100_MODEL"} ${X100_EFFORT:+--effort "$X100_EFFORT"} ${X100_OPT_CONTEXTWINDOW:+--context "$X100_OPT_CONTEXTWINDOW"} --task "$X100_TASK" --stream
```

Set it with `100x config set review.command '<the line above>' --global` and `100x config role review --model muse-wonder-1.0 --option effort=max --option contextWindow=300k --global`.

The Task tool is not a way to start a helper in Cursor, and neither is `cursor-agent`. Cursor logs a Task helper start only when some hook is set for `subagentStart`, and `100x review-verify` reads that log, so it can check an old Task helper and nothing else.

### codex

From memory of its docs. Check `codex exec --help` first.

```sh
codex exec ${X100_MODEL:+-m "$X100_MODEL"} ${X100_EFFORT:+-c model_reasoning_effort="$X100_EFFORT"} --sandbox workspace-write "$X100_TASK"
```

The sandbox lets it write in the project and keeps it out of the rest of the machine. If the project's run command needs more, widen it from the app's own docs, one rule at a time, and never to full access.

### gemini

From memory of its docs. Check `gemini --help` first.

```sh
gemini ${X100_MODEL:+-m "$X100_MODEL"} -p "$X100_TASK"
```

Run this way it reads and answers, and stops at any tool that needs approval. Add the commands the judge needs to the app's own allow list, which `gemini --help` names, and never a mode that turns approvals off.

### agy

The Antigravity CLI. It is where Gemini is reachable on an account whose Gemini CLI sign-in is refused with "This client is no longer supported for Gemini Code Assist for individuals". Flags read from `agy --help` in 1.4.5 and run against that version on macOS. It answered `-p` and wrote a file in the project when `write_file(*)` was allowed. It is the last choice among the judge commands on this page, and nothing in 100x picks it for the owner.

**Treat it as no sandbox at all.** Run it on a project the owner wrote, in a checkout that can be thrown away, and in a container or on a machine that holds no credentials when somebody else wrote the project. The rules that wrote a file in 1.4.5 are written out in [docs/judge-agy.md](https://github.com/DeadInternetStudios/100x-engineer-skill/blob/main/docs/judge-agy.md), with the runs that measured them. They are not printed here and they are not shipped in the skill: the write rule that worked was `write_file(*)`, and a page an agent reads should not hand out a line that grants every file the account can write. `agy` is still the app that runs the skill in Antigravity. Only the judge command is kept out of the skill.

Set the model as its family id when you also set an effort: `100x config role review --model gemini-4-neon --option effort=high --global`. An id that carries the level, as `agy models` lists them, and `--effort` in the same run make the app refuse: `--model gemini-4-hydrogen-high conflicts with --effort=low`. The family id alone ran even where the list showed only the suffixed ids.

Three things the runs showed, and none of them is a narrowing:

- **No path-scoped write rule was honored.** `write_file(<absolute path>)`, the form the app documents for its own access grants, was refused for a file, a folder, a folder with a trailing slash and a `**` under it, and so were `.100x/**` and `**`. Only `write_file(*)` wrote, and that is every file the owner can write.
- **The command rules did not narrow the shell.** With only `command(git diff)` allowed, the judge ran `git log`, `git status` and `ls /`. A `deny` rule does take effect: a denied file stayed unchanged while `write_file(*)` was allowed.
- **`--mode plan` refuses writes**, so a judge that has to write its findings file cannot use it, and `--sandbox` did not stop the write in the runs checked.

So a judge through `agy` runs with the owner's permissions and can run commands the allow list does not name. Do not read the list as a sandbox, and use `claude`, `codex` or `gemini` as the judge when one of them can act on that account. **This paragraph is the part the owner has to read before saying yes**, and `setup` cannot write this command for the owner, because the rules it needs are kept out of the skill: `setup`'s line about a command judge running "under an allow rule that names the commands it may run" is true of `claude` and false here. Nobody has run a full review through it yet.

The weekly allowance is one more reason a backup judge on the same account cannot save a run. When it is spent, `agy` exits 3 before reading the task, and `100x review-run --fallback` re-runs this same command with the backup model on that same account, so the backup fails the same way. A backup that has to survive a spent allowance is another app's command, set as `review.command` before the run rather than by this command.

### opencode

From memory of its docs. Check `opencode run --help` first. The model is `provider/model`, and a subscription provider such as OpenCode Go adds its own prefix, `opencode-go/kimi-k3.1-pro`.

```sh
opencode run ${X100_MODEL:+-m "$X100_MODEL"} "$X100_TASK"
```

### pi

No template here. Pi asks for no approval before a tool call and takes no allow rule for commands, so a judge started through it would run with the owner's permissions and could run any command. That breaks the rule above. Judge through one of the commands before this one, through the app's own subagent tool, or with `100x-solo`, whose stage 6 is a written challenge by this model. Pi's own `containerization.md` documents running Pi in a container; a judge there would need `100x` and Playwright in the image too, which this suite does not set up. Stock Pi has no subagent tool either, so a run that wants children goes without them.

