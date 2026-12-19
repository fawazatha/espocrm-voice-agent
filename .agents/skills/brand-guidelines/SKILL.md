---
name: brand-guidelines
description: The Contact Card visual and UX brand system for Jot, the voice agent that fills in a CRM contact. Use for any screen, component, colour, type, motion or UI wording in web/.
---

# Jot Brand Guidelines: Contact Card

Reference canvas: [Voice agent brand and screens](https://claude.ai/artifact/C574DiN1wN4inquLWdH2Bk) (private to the owner). "Jot" is a working name, so write it in one place, `web/src/shared/brand.ts`.

## The Idea

**You talk, and a contact card gets filled in.** The card is the interface, and the way each detail is written says how far it has got:

| State | Meaning | Look | Label |
| :--- | :--- | :--- | :--- |
| Pencil | Heard, not on the form yet | `--pencil`, weight 400, dashed line | `Heard` |
| Ink | Read back from the CRM form | `--ink`, weight 700, solid line | `On form` |
| Stamp | The record was saved | Red stamp over the card, with the time | `Saved` |

- A state is never shown by colour alone. Weight, line and label change with it.
- When the caller changes a detail, the old value is struck through in red and the new one is written in pencil beside it. It turns to ink once the form shows it.
- Never skip ahead. A wrong "Saved" costs more trust than a slow one.

## Color System (`web/src/foundations/tokens.css`)

| Role | Token | Value |
| :--- | :--- | :--- |
| Desk, the page background | `--desk` | `#F7B9C4` |
| Text, buttons, borders, anything done | `--ink` | `#1C2B9A` |
| Link and button hover | `--ink-deep` | `#11195C` |
| Cards and the CRM frame | `--card` | `#FFFFFF` |
| Heard, not done | `--pencil` | `#5F6470` |
| The caller's words on the desk | `--pencil-dark` | `#3F434D` |
| Ruled lines on a card | `--rule` | `#B8C3F2` |
| Stamp, strike-through, the card's top rule | `--stamp` | `#C8102E` |

Text needs a contrast of 4.5. Measured:

| Text color | On `--card` | On `--desk` |
| :--- | :--- | :--- |
| `--ink` | 11.3 | 6.8 |
| `--pencil-dark` | 9.9 | 6.0 |
| `--pencil` | 5.9 | 3.6, lines and shapes only |
| `--stamp` | 5.9 | 3.6, lines and shapes only |

- The desk is one flat pink, edge to edge, in every theme. There is no dark version.
- Red is for the card and the stamp only. Errors use ink and plain words, so red always means the same thing.
- The CRM keeps its own colors inside its frame. Never restyle it.

## Typography

- **One family: Atkinson Hyperlegible Next.** It keeps I, l and 1 apart, and O and 0, which matters where people check spelled names and emails. Fallback: Verdana, then sans-serif.
- Page titles: weight 800, `-0.04em` tracking, line height about 1, 42 to 78px.
- Body: 17 to 22px at weight 400. Nothing under 14px.
- Sentence case everywhere. No uppercase labels, no monospace. The call timer uses tabular figures.

## Shape, Layout & Motion

- Square corners. The card has one cut corner at the top right with a blue fold. Borders are `2px` ink.
- No shadows. Cards sit on the desk because white on pink is enough.
- A card may tilt 2 to 3 degrees on the start and saved screens, where it is a picture. During a call it is straight, because people read from it.
- **The written line** shows who is talking: a ruled line that writes while someone speaks, pencil for the caller and ink for Jot. It is flat when nobody talks and follows the real audio level.
- During a call the CRM gets most of the width, and the card, the last words and the controls sit beside it. On a phone they stack in that order, with the controls always in reach.
- Motion only shows a real change: pencil turning to ink, the strike-through, the stamp landing. Keep each under 250ms, and off under `prefers-reduced-motion`.

## Voice & Wording

- Short and plain. Say what happened, then what is needed: "Austin is in. Should I save it?"
- Buttons say what they do: `Start talking`, `Type instead`, `End call`, `Open the contact`.
- Never claim something that has not happened. No "Oops", no exclamation marks, no slogans.
- An error says what went wrong and what to do next: "The microphone is blocked. Allow it in your browser, or type instead."
- The start screen always says that Jot is an AI, who processes the voice, and that the CRM is a public demo, so the caller should use a made-up person.
- Sample people are made up, with `example.com` emails.

## Never

- Glowing orbs, sound-wave bars, gradients, glass or blur
- Inter, orange accents or anything that copies the Cedric site, its name or its logo
- Rounded card grids, pill badges, icons in colored circles, emoji
- Handwriting or typewriter fonts. Pencil and ink are shown by weight and line.
