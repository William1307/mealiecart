Look at the current state of the MealieCart repository and produce a build plan.

Steps:
1. List every file that exists in backend/ and frontend/src/
2. Cross-reference with the full file tree in CLAUDE.md
3. Identify what is missing, what is stubbed, and what is complete
4. Produce an ordered build plan: what to implement next, in what order, with the reason for the ordering
5. For each remaining module, estimate whether it depends on another unbuilt module

Output format:
## Current state
[table: file | status (done/stub/missing)]

## Recommended build order
1. [module] — [why first]
2. [module] — [depends on 1]
...

## Blockers
[anything that needs a human decision before it can be built]
