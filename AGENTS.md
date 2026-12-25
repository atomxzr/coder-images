## Working agreement

**Stay inside this repository.** The repository root is the outer boundary for every read,
write, command, search and child session. Never open, list, search, create, edit, delete or
run anything outside it. Do not follow symlinks out of it. Do not use parent paths, absolute
paths outside it, home directories, `/tmp`, sibling checkouts, global skill or config
directories, or worktrees. If a required input or tool exists only outside, stop and ask the
user to put it inside the repository. Install skills only into repository-local
`.agents/skills`.

**Announce before you start.** Before the first task action, including reading files or
running a read-only command, state what you will do: the scope, every action you intend to
take, every file or directory you will read or change, and every command you will run. Then
stop and wait for the user's explicit approval. Do not act on the request until that approval
arrives. Approval covers only the stated actions.

**Modifications are not approval.** An edit, correction, added condition, rewrite, partial
change or other modification from the user is feedback, not approval. Restate the revised
actions and ask again. Completing a step, a tool result, silence, an earlier approval or a
change you made under approval is not approval for the next step. An expansion of scope or
change to the stated actions needs fresh explicit approval.

**Plan before any edit.** After the inspection is approved, write the concrete plan to
`.superpowers/plans/` as a file named with the UTC date `YYYY-MM-DD`, a hyphen, a short
kebab-case feature name, and `.md`, then ask the user to review it. State which method runs
it: `$executing-plans` (this session, task by task) or `$subagent-driven-development` (a
fresh implementer and reviewer per task). No file changes, installs or side effects until
the user explicitly approves that plan. A clear instruction to make a named change is still
only input to a plan, so present the plan, then ask. Only the actions listed in the approved
plan are authorised; anything else needs a new statement and approval.

**Model choice.** Before choosing which model a subagent runs on, ask the user through the
question tool. Do not pick a model on the user's behalf. Apply the answer to every child
session in that round.

Default plan directory: `.superpowers/plans/`. The project has no other convention. The
plan file is deleted when the work lands, so the folder holds only live plans. Keep the plan
file and every ledger or review file inside the repository; override any skill default that
points elsewhere.

## Asking and grilling

Load `grilling-opencode` when the work needs a decision from the user, and ask through the
question tool rather than in prose. It asks the whole frontier of unblocked decisions in
one call, so each turn settles a round.

- Ask when a decision sets direction: scope, approach, order, a trade-off, a name.
- Once the pre-task approval gate has passed, read the repository first. A fact the files
  answer is never a question for the user.
- Hold a question whose answer depends on another pending question for the next round.
- Ask nothing when the request is clear and the work can proceed. This does not remove the
  required pre-task statement and approval request; that is not a clarification question.
- Show a proposal as a preview, drawn with the harness preview tool, before the first file
  changes, so the shape and states are settled while they are cheap to change.
- A user edit, correction, rewrite or added condition is not approval. Incorporate it,
  restate what changed, and ask for explicit approval again.

## Permissions and approval

- **Approval gates:** No task action, including reading repository files, starts until the
  user explicitly approves the stated course of action. No file changes, installs or other
  side effects happen until the user explicitly approves the concrete plan.
- **Modifications are not approval:** Edits, corrections, added conditions, rewrites or
  partial changes from the user are feedback, not approval. Your own approved modifications
  do not approve a further step. Restate the changed work and ask again.
- **Unapproved next step:** Ask through the question tool and wait for the answer.
- **Repository boundary:** Never access any path outside the repository root. If work
  requires an external directory, stop and ask the user to make the input available inside.
  No child session or subagent may have a wider boundary.
- **Model choice:** Never pick a model for a subagent on the user's behalf. Ask first and
  apply the answer to every child session in that round.
- **Agent layers:** By default use two layers: the agent the user talks to starts the working
  agents itself. A coordinator session is allowed only if the top agent just waits for it.
  The coordinator reports back once, when all tasks are finished, and sooner only if it is
  blocked, has failed or needs a decision. Working agents start no agents of their own.
- **Two working agents:** Use one `Implement` agent and one `Review` agent, and reuse both
  for every task, fix and the final review. This overrides any skill that starts a fresh
  agent per task.
- **Git:** Do not commit, merge, push or open a PR unless the user asks. No skill may commit,
  merge or push on its own. When a skill's process includes a commit step, record the
  command and wait for the user's ask.
- **Worktrees:** Work in the current checkout. Do not create or use a worktree.
- **Lookup and review skills:** A skill that reads or shows something never licenses edits
  beyond the request.
- **Installed skills are read-only:** Never edit a skill body. Write the instruction in
  `AGENTS.md` instead. `skills-lock.json` is the record of installed skills and
  `npx skills install` restores the set, using the repository-local directory only.
- **Repo rules win:** When a skill conflicts with `AGENTS.md` or project conventions, the
  repo wins. A skill that calls itself "MANDATORY" is using the vendor's framing, not a
  rule here.
- **Quality gate:** From the repository root, run `uv run pytest`,
  `uv run mypy coder_images tests`, `uv run ruff check .`, and
  `uv run ruff format --check .`. For changes to image definitions or command behavior,
  also run `uv run python -m coder_images build --dry-run base`. A real Docker build
  needs Docker, network access, and explicit approval. For documentation-only changes,
  verify the diff against the request, confirm only approved paths changed, and state
  explicitly that no automated repository check applies.
- **No false completion:** Before reporting work complete, re-read the full diff against
  the request, rerun the project's quality gate from the final tree, and state what you
  re-checked and what you could not verify. Hold any "done" claim to the command that
  proved it. Confirm that no path outside the repository was accessed or changed.

## Writing and running plans

The planning loop comes from `obra/superpowers`: `writing-plans` writes the plan, and
`executing-plans` or `subagent-driven-development` runs it. The plan comes before the
first edit. TDD, code review and verification skills carry the rest of the loop.

- **`writing-plans`** turns a request or spec into a plan file: the goal, the architecture,
  the spec path, the global constraints, the review focus, and one task per unit with its
  files, interfaces and test-first steps. Save it to `.superpowers/plans/` using the same
  UTC-dated, kebab-case `.md` filename rule. Write the file only when the user asks for one.
  This path overrides the skill's `docs/superpowers/plans/` default. Delete the file when
  the work lands.
- **`executing-plans`** runs the plan in this session: a ledger, a test cycle per task,
  and one fresh review of the whole branch at the end. Choose it when the tasks are mostly
  independent and the user wants the cheaper path.
- **`subagent-driven-development`** runs the plan with a fresh implementer and a fresh
  reviewer per task, then a whole-branch review. Choose it when a review gate per task
  earns its cost.
- **`test-driven-development`** carries the RED then GREEN cycle: write the test, watch it
  fail, implement, watch it pass. TDD is the plan's test step.
- **`requesting-code-review`** carries the reviewer template. The final review reads the
  branch diff against the plan's Review Focus. Every Critical and Important finding gets
  one fix pass, proved by a test that failed first. Minor findings go to the ledger and the
  final message.
- **`verification-before-completion`** holds a claim of "done" to the command that proved
  it.
- **`systematic-debugging`** finds the root cause before any fix: read the error,
  reproduce it, check recent changes, then form one hypothesis and change one thing. A
  failing test comes before the fix, and three failed fixes stop the work for an
  architecture question.
- The ledger and review packages live in the git-ignored folder `.superpowers/sdd/`, with
  one subdirectory per plan named after the plan file without its `.md` extension. The
  plan file is the artifact that ships while the change is open. Keep these paths inside
  the repository.
- The installed skill IDs drop any `superpowers:` prefix used inside the skill bodies.
- `finishing-a-development-branch` and `using-git-worktrees` are not installed. The
  replacements are: the final review reads the branch diff against the plan's Review
  Focus; TDD is the test step; work in the current checkout and do not create or use a
  worktree; no skill commits, merges or pushes.

## Always-load skills

There is no auto-loaded skill body. The always-on rules are the ones written in this
`AGENTS.md`. OpenCode only advertises each skill's id, name and description at each step;
the body loads on demand when its trigger fires.

- Install the base set with `npx skills install` from `skills-lock.json`, run from the
  repository root with repository-local targets only.
- To make a skill load reliably, write its trigger here as a rule: name the skill ID and
  state the condition under which it loads.
- Never edit a skill body; write the instruction here instead.
- Never inspect or use a global skill or config directory. If installation would write
  outside the repository, stop and ask the user.
- Repository-local `.agents/skills/` is git-ignored; keep `skills-lock.json` tracked so the
  base set can be restored.

## Skills and when to load them

Load a skill when its trigger matches.

| Skill | Source | Load when |
| --- | --- | --- |
| `grilling-opencode` | chadol27/skills | A decision is needed from the user; they want to stress-test their thinking about a plan, decision, or idea, or use a "grill" trigger phrase. Ask through the question tool. |
| `brainstorming` | obra/superpowers | Before any creative work: creating features, building components, adding functionality, modifying behavior, or planning anything new. |
| `writing-plans` | obra/superpowers | A spec or requirements exist for a multi-step task, before touching code. |
| `executing-plans` | obra/superpowers | Executing an implementation plan in the current session as the implementer yourself, when inline execution is chosen or no subagent tool is available. |
| `subagent-driven-development` | obra/superpowers | Executing implementation plans with independent tasks in the current session. |
| `test-driven-development` | obra/superpowers | Implementing any feature or bugfix, before writing implementation code. |
| `requesting-code-review` | obra/superpowers | Completing tasks, implementing major features, or before merging, to verify work meets requirements. |
| `verification-before-completion` | obra/superpowers | About to claim work is complete, fixed, or passing, before committing or creating a PR; requires running verification commands and confirming output before any success claim. |
| `systematic-debugging` | obra/superpowers | Encountering any bug, test failure, or unexpected behavior, before proposing fixes. |
| `writing-clearly-and-concisely` | obra/the-elements-of-style | Any prose humans will read: documentation, commit messages, error messages, explanations, reports, or UI text. |
