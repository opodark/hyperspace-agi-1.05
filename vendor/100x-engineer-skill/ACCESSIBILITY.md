# Accessibility

100x should work for you whether you use a screen reader, a keyboard, large text or reduced motion. If something gets in your way, that is a bug, and we want to hear about it.

## What this covers

- the `100x` command line tool
- the report and the gallery it makes, which open in your browser
- the README and the docs

It does not cover the coding agent you run 100x in, or the apps 100x builds for you.

## What works today

- **Command line.** The output is plain text. Results come as words, such as `ok`, `warn` and `fail`, so nothing depends on colour.
- **Report and gallery.** They follow your reduced motion setting and show which control has the keyboard. The gallery also follows your light or dark setting. Tests check the contrast of every colour palette 100x offers.
- **README.** Pictures have a text alternative, and the animated ones have a still version for reduced motion. The badges at the top say their result in words as well as colour.

## Known limits

- We have not tested the report, the gallery or the command line with a screen reader.
- We have not audited anything against WCAG, so we claim no level of conformance.
- Some pictures in the docs hold a lot of text. Their text alternative is a summary.
- No native speaker has reviewed the translated READMEs, and that includes the text alternatives of their pictures.

## Report a barrier

[Open an accessibility report](https://github.com/DeadInternetStudios/100x-engineer-skill/issues/new?template=accessibility.yml). Say what you were trying to do, what got in the way, and which assistive technology, browser and system you use. You don't need to know the cause or the fix.
