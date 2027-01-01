# Keeping a glossary and decision records

Use this only after the user has agreed to it. Write each entry as soon as it is
settled, not in a batch at the end, so a cut-off session loses nothing.

## Terms

When a domain term is settled, not just mentioned, add or update that one entry.
Use the file the user or the project instructions name, otherwise an existing
`GLOSSARY.md` or `LANGUAGE.md`. If several exist and none clearly governs, ask.
Create `LANGUAGE.md` only when there is none.

- Follow the file's format. In a new file, use a table with the term, a
  one-sentence definition, and aliases to avoid.
- Say what the term is, in the words an expert in that domain would use. When
  several words compete, pick one and list the others as aliases to avoid.
- Skip general programming terms and the names of modules or classes.
- Match on the main name and leave every other entry untouched.

## Decisions

Offer to record a decision only when all three are true:

- **Hard to reverse:** undoing it later is expensive, such as a data shape, a
  public contract or a framework.
- **Surprising:** a capable reader would ask why it was done this way.
- **A real tradeoff:** something good was given up.

Most interviews produce none. Record the decision, the reason and what was given
up. Use the folder that already holds the project's decision records, commonly
`docs/adr/`, `docs/decisions/` or `adr/`. If there isn't one, offer to create
`docs/decisions/`.

## If a write fails

Tell the user, carry on with the interview, and put the entry in the final
summary so it isn't lost.
