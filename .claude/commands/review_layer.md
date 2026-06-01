Review the following module(s) for correctness: $ARGUMENTS

Check each file against these criteria and report findings:
1. Does every function/method use async/await correctly? No sync blocking calls?
2. Does it match the interface defined in CLAUDE.md and mealiecart-spec.md?
3. Are all imports resolvable given requirements.txt?
4. Are there any hardcoded values that should come from config.py instead?
5. Are passwords or tokens ever logged or returned raw in API responses?
6. Are error cases handled (try/except with meaningful log messages)?
7. Does it match the FastAPI conventions (routes prefixed /api, static mount last)?

For each issue found: state the file, line, problem, and the fix.
Do not modify files during this review — report only.
