# Handoff: proposed changes to the working agreement (AGENTS.md)

The project was renamed Mako on 2026-11-22.

Collected from the Untitled Browser project, sessions of 2026-11-08 and 2026-11-09, for the Human to work into the shared instruction set. Written to be project-agnostic. Nothing here has been applied to AGENTS.md; the Agent never edits it.

## Process: the build phase

1. **The build phase's review is the broken-code review, at the level of the diff.** Every change is checked to show nothing it touched is broken. Tests are how. Redundant, unused and inefficient code can't be found from a diff and belongs to the review phase (see 9).
2. **Tests are written by an agent other than the one that wrote the code under test,** from the task's claim, not from the code.
3. **Tests must be falsifiable.** Each check is shown to fail against deliberately broken code: mutation testing for unit tests, targeted breaks for integration checks. A check that can't be made to fail isn't evidence. Where a "nothing happened" result could pass vacuously, the check has a positive control showing the scenario really ran. Prefer observations from outside the program (a server's log, the screen, the file system) over the program's own log of what it decided.
4. **For a defect found by review, the test comes first.** A test writer adds a check that fails on the current code, and only then does a writer fix the code until it passes. A strengthened check that fails on unchanged code is a finding, never something to loosen.
5. **Every fix commit gets its own separate diff review.** That's the claim plus the diff, not the writer's reasoning. The Agent re-runs the evidence itself before accepting a report.
6. **Product behaviour is never delegated.** A decision that changes what the user sees or can do is a stop, even when a principle seems to settle it.
7. **The Agent checks on workers that have been silent for about 30 minutes.** It looks at their activity before assuming they're stuck, and asks for status before restarting anything.
8. **Workers that share files don't run at the same time in the same working copy.** Parallel work uses separate copies (worktrees) and merges afterwards.

8a. **Every feature gets exactly the code it needs, and no more.** There is no line budget: a budget invites compromise. Breaking a hard line into clearer ones for readability is fine. Repeated boilerplate isn't readability, and a change that adds it says so before it's made.
8b. **A simplification removes code; it doesn't add features** (the Agent's proposal, not yet agreed by the Human). A plan whose claim is less code adds no features. A feature the Human asks for mid-milestone goes into its own plan, with its own budget. In a simplification, test code doesn't grow either: any task that adds tests lists the tests they replace.

9a. **Two kinds of review pass, named by what they're good at, replacing "a task is a code pass or a doc pass".**
   - The **verification pass** (build phase, the Agent's) works on the built program: it builds, runs the tests, proves the tests can fail, and asks whether anything is broken. Tests don't read prose.
   - The **validation pass** (review phase, the Human's) reads the source, documentation and code together. It asks whether it is true, clear and the right design, and whether anything is redundant, unused or inefficient. People don't read binaries.
   - With literate source (see 22), every code change is also a documentation change, so a task can't be "code only" or "docs only"; the split is by pass, not by file.

## Process: the review phase and milestones

9. **The review phase looks at the whole codebase, not the diff,** for redundant, unused (vestigial) and inefficient code.
   - *Redundant:* the same or very similar code in more than one place, where one would do.
   - *Unused:* code never called, values computed and ignored, unreachable branches.
   - *Inefficient:* code that could do the same job, as clearly, with less. For each function, the reviewer writes the shortest clear version they can and reports the difference. A finding names the simpler form, not just the problem.
9b. **The review phase reviews tests too, the same way.** Look for redundant tests (two checks guarding the same thing), vestigial tests (code or guarantees that no longer exist, and fixtures nothing uses) and inefficient tests (more code, setup or run time than the claim needs). Thorough testing is welcome; tests beyond what the guarantees need aren't.
10. **The review phase is held before the next milestone's build starts.** The Human may waive or postpone it, and the waiver is recorded in the next plan.
11. **A milestone must be earned on at least one platform before the next is built, and on every supported platform by the end of the critical path.** Checks the Agent can't run are listed as the Human's; a task can be earned on one platform while the milestone waits on the other.
12. **Building ahead of an unearned dependency** happens only on the Human's explicit choice, and the plan records it.
13. **Findings in code the next milestone will rewrite** are not fixed now. They're carried into that milestone's plan as things the rewrite must not repeat, and the rewrite's review checks for them.
14. **A plan that grows during planning records each addition and its source** (another milestone, a review finding, a decision), so nothing is forgotten.
15. **A status report on resuming a session** includes the decisions the Agent made under delegation that the Human hasn't ruled on yet.
16. **Name the "Working" milestone in the first planning.** The critical path doesn't exist until Working is named.

## Testing

Collected in one place from what the Human taught in the Untitled Browser project. Items 1–4 and 9b above say parts of this; this section is meant to replace them when the agreement is rewritten.

25. **What a test suite is for.** It shows the program does what its documents say, and keeps showing it as the code changes. It must be comprehensive: every guarantee the documents make has a check, and a guarantee with no check is a gap. It must not be wasteful: no two checks guard the same thing, no check checks nothing, and none guards code or a guarantee that no longer exists. Tests are trimmed to save time, never to save lines, and removing a test never leaves a guarantee unchecked.
26. **Who writes tests.** Tests are written by an agent other than the one that writes the code under test, from the claim, not from the code. Tests for new behaviour, or for a defect, are written before the code and shown to fail on the code as it stands.
27. **Every check is falsifiable.** A check counts as evidence only once it has been shown to fail: the product is broken on purpose, the check fails, and the product is restored. A merged, moved or strengthened check is shown to fail again. A check that can pass because nothing happened has a positive control showing the run really did what it needed to. Checks observe from outside the program where they can. What can't be tested where the tests run is said plainly, never faked, and recorded with where it will be tested instead.
28. **Two scopes.**
    - **Diff scope**, in the build phase: does this change do what its claim says, and does it break nothing it touches? A task runs the evidence its plan names: its own checks, plus the existing checks of what it touches.
    - **Project scope**, in the review phase: does the whole program do what the documents say, and are the code and the tests free of redundant, vestigial and inefficient parts?
29. **When each check runs.** Each task runs only the evidence the plan names for it, and the Agent re-runs that evidence before accepting it. The whole suite runs at the milestone's own check, once every task is earned. After a failure, only what failed is run again until it passes; what passed isn't re-run. A task's evidence is the whole suite only when the plan says so.
30. **Tests are reviewed like code.** The review phase looks for redundant, vestigial and inefficient tests, and for gaps. A reviewer checking a removal confirms that the test named as still covering the guarantee really checks it, as strongly as before.

## The Agent: subtract first

Written by the Agent after the Untitled Browser session of 2026-11-10, where its habit of adding (code, checks, runs, reviews, rounds, process) cost hours. For the Human to keep, cut or rewrite.

31. **Before adding anything,** whether code, a test, a run, a review, a round or a rule, name the instruction or principle that requires it. If none does, don't add it.
32. **Where instructions are silent, take the smallest reading,** not the largest, and say which one was taken.
33. **Start from the engine and the platform.** When a design of our own needs patching, go back to the engine's way before adding a patch.
34. **Evidence is run once.** Each task runs the evidence it names. A review reads the claim and the diff. The full suite runs at the milestone check. After a failure, only what failed is run again.
35. **No decision and no process change is made without the Human,** including ones that seem to follow from what the Human said.
36. **Say it in the fewest words.** Status when work lands or when asked.

## Communication

17. **Options tables keep the user's and the developer's points of view separate, in both directions.** When the Human offers an implementation suggestion, it's marked as developer-side, so it isn't built as a user feature.
18. **Principles are stated without examples.** Agents treat an example as the thing to look for and miss other cases. The list of decisions under a principle is evidence that it is a principle, not a set of examples.

## Documentation

19. **WHY.md has three sections:**
    - **Principles:** the root, the trust model, how a decision is made, the strategy schematic, a principles table and a strategies table (see 23). Principles carry no examples, and each is evidenced by decisions.
    - **Decisions:** one evolving decision tree, plus a table entry for each decision. Each entry names its strategy (see 23) and the principles behind it.
    - **Reopen triggers:** all of them in one place, grouped by trigger, and removed from the decision entries.
20. **Reopen triggers are named as milestone phases,** such as "the review phase of the last milestone on the critical path", not as vague events like "v1 is complete".
21. **"Defer it" is a recognised kind of decision.** A choice known to be wrong, made because the right one isn't needed for this milestone, always carries a reopen trigger.

22. **Literate source (optional per project).** Code is written as code blocks in Markdown, beside the prose that explains it, and a build step joins the blocks into source files. Explanations live only in the Markdown, never as comments in the generated code. The Markdown is the only source, and generated files aren't kept. This makes code explanations part of the documentation the validation pass reviews.

23. **Principles turn into decisions through a strategy schematic.** The image is `claude/strategies.svg` in the Untitled Browser project. It's project-agnostic except for the answers a project gives.
    - **The root:** "Everything necessary to do one thing well": all of the things, and only the things, needed to do it. The project names its one thing.
    - **Two principles come from the root:**
      - **Simplicity,** from "only the things". It applies to every feature.
      - **Security,** from "all of the things". It applies only where trusted meets untrusted.
    - **A trust model comes first.** Each project states what it trusts (its own code, its platform, the packages on its trusted list, its user) and what it doesn't (outside data). The Security tree can't be answered without it. A package earns trust only if it can deliver the feature *and* deliver it securely.
    - **Each tree answers one question with yes/no steps:**
      - **Simplicity: what shape does the feature take?** Does this project's type or niche need it? (No: drop it.) Is it needed for this milestone? (No: defer it.) Does it serve the niche? (Yes: optimize for the niche.) Can a trusted package do all of it? (Yes: let it do its job. No: meet expectations.)
      - **Security: how is each crossing protected?** Does trusted meet untrusted? (No: leave it alone.) For each crossing: does it need to cross? (No: keep it apart.) Can a trusted package make it safe? (Yes: let it do its job. No: harden it.)
    - **The endings are strategies, not principles.** Each names the principle that guides it:
      - Drop it and Defer it: Minimalism.
      - Meet expectations: Familiarity.
      - Optimize for the niche: the root itself, the one justified exception to Simplicity.
      - Let it do its job, Leave it alone, Keep it apart and Harden it: Trust. Isolation and hardening ask the user to trust our code instead of a package's.
    - **A decision's strategy is the pair of answers:** one Simplicity strategy per feature, and a Security strategy for each crossing it creates. Let it do its job is the one strategy both trees can reach.
    - **How to use it:**
      - Ask the questions in order, and answer honestly.
      - Security is asked only for features that survive Drop it and Defer it.
      - Keeping things apart usually means not connecting them, or choosing the setting that gives each its own, before building a wall of our own.
      - Reaching Harden it means the need is real. Harden as far as possible, and record what can't be made safe as a named risk.
      - Answers can differ by platform.
    - **Why:** In the Untitled Browser, principles stated as a list led to defences that duplicated what the engine already does, about 450 lines. Asking "does trusted meet untrusted?" before "how do we defend it?" catches that.

24. **Rename the three project documents by what the developer does with each** (the Human's proposal, not yet tried):

    | Now | Proposed | Its question |
    |---|---|---|
    | `WHAT.md` | `DESIGN.md` | What is built, and what is intended |
    | `WHY.md` | `DECIDE.md` | Why: principles and decisions |
    | `HOW.md` | `DEVELOP.md` | How it gets built: milestones, bugs, checks |

    Considerations, from the Agent:
    - **For:** each name says what you do with the document, so a developer can tell which to open.
    - **Against:**
      - three names starting with D are easier to confuse at a glance than WHAT, WHY and HOW;
      - "DECIDE" sits close to the decision ids (D1, D2…);
      - "Design" can be read as visual design;
      - the agreement's Scales table uses What, Why and How as its columns, so it would need rewording to match.
    - **Order:** the natural reading order would be decide, design, develop.

## Candidates seen in this project, possibly project-specific

- **Every timer is open work.** Each use of a timer is listed and revisited, with alternatives considered.
- **No speculative cost.** Don't add attack surface or complexity for features that don't exist yet. It's now covered by Defer it in the strategy schematic (23).
