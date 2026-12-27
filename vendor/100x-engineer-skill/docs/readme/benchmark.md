# The benchmark section

The README has a hidden marker under "Let it cook" for the owner's comparison: three apps, each built twice from the same prompt, once with 100x and once with the same agent without it.

To fill it in:

1. Put the pictures in `docs/readme/pictures/`, 800 px wide or less, WebP or JPEG, about 20 KB each. The page and everything it links may weigh 600 KB.
2. Paste the section below into the `markdown` of the block named `benchmark` in `docs/readme/readme.spec.json`, in place of the marker, with the real words and numbers.
3. Build the README, then add a key for each new line to `scripts/readme-locales.mjs`.

Say what was the same (model, effort, prompt, app), what each run cost, and where 100x was not better. A table with one honest loss is believed more than a clean sweep.

## The section to paste

```markdown
## Same prompt, with and without

Three apps, each built twice by <agent and model> from the same sentence. The only difference is 100x.

| The prompt | Without 100x | With 100x |
|---|---|---|
| \`<prompt 1>\` | <img src="docs/readme/pictures/bench-1-without.webp" width="260" alt="<what it shows>"><br><what a user hits first> | <img src="docs/readme/pictures/bench-1-with.webp" width="260" alt="<what it shows>"><br><what a user hits first> |
| \`<prompt 2>\` | | |
| \`<prompt 3>\` | | |

| | Without 100x | With 100x |
|---|---|---|
| Time | | |
| Share of the plan used | | |
| Things that broke when we tried to break them | | |

[Both versions of all three apps, and every prompt](<link>)
```
