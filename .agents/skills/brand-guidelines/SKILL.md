---
name: brand-guidelines
description: The visual and UX brand system for Jot, the voice agent that fills in a CRM contact. Use for any screen, component, colour, type, motion or UI wording in web/.
---

# Jot Brand Guidelines

"Jot" is a working name, so write it in one place, `web/src/shared/brand.ts`.

## The Idea

**One real material, then nothing that does not need to be there.** The start screen is a single picture of a ribbed green wall in late sun, with one headline on it. Every other screen is near white, set in black type with thin lines, so the CRM and the words stand out.

The owner's reference is [quartr.com](https://quartr.com/): its restraint, type and space. Take the principles only. Never use its pictures, logo, wording or page layouts.

## The Picture (`web/src/assets/wall.webp`)

- Drawn by `web/art/render_wall.py`, so there is no license to check. Change it there and render it again.
- It appears in three places: the whole start screen, the wait for the CRM, and behind the finished contact. Nowhere else.
- White text on it stays on the shaded part. Measure the contrast after any change, at 2560, 1440 and 390px.

## Contact Details

The way each detail is written says how far it has got:

| State | Meaning | Look | Label |
| :--- | :--- | :--- | :--- |
| Pencil | Heard, not on the form yet | `quiet`, weight 400 | `Heard` |
| Ink | Read back from the CRM form | `ink`, weight 500 | `On form` |
| Saved | The record was saved | Green check beside the title, with the time | `Saved` |

- A state is never shown by color alone. The label changes with it.
- When the caller changes a detail, the old value is struck through and the new one is written beside it in `quiet`. It turns to `ink` once the form shows it.
- Never skip ahead. A wrong "Saved" costs more trust than a slow one.

## Color System (`web/src/foundations/tokens.css`)

| Role | Token | Value | Contrast on `paper` |
| :--- | :--- | :--- | :--- |
| Page background | `paper` | `#FBFCFB` | |
| Contact on the picture, fields | `card` | `#FFFFFF` | |
| Text and the main button | `ink` | `#111312` | 18.1 |
| Main button hover | `ink-soft` | `#2C302E` | 13.0 |
| Labels, the caller's words, CRM steps | `quiet` | `#626966` | 5.5 |
| Thin lines and borders | `line` | `#E3E6E4` | lines only |
| Text on the picture | `light` | `#FCFDFC` | |
| Shown until the picture loads | `wall` | `#26312B` | |
| Saved, and nothing else | `done` | `#2C6A4E` | 6.2 |

- Text needs a contrast of 4.5.
- Green text means saved. Errors use ink and plain words.
- The CRM keeps its own colors inside its frame. Never restyle it.

## Typography

- **One family: Inter**, with its display shapes for large sizes. Fallback: the system font.
- Headline: 42 to 82px, weight 550, tracking `-0.04em`, line height 0.98. Page titles: 32 to 44px.
- Body 15 to 17px at weight 400. Nothing under 13px. Weight never goes above 600.
- `exact-letters` is on wherever names and emails are checked, so I, l and 1, and 0 and O, can be told apart.
- Sentence case everywhere. No uppercase labels, no monospace. Times use tabular figures.

## Shape, Layout & Motion

- Corners are 6px on controls and 8px on frames. Lines are 1px.
- One soft shadow, `lifted`, only on the CRM frame and on the contact that lies on the picture.
- Space separates things first, a thin line second, a box last.
- **The voice line** shows who is talking: a thin line that moves with the real sound and lies flat when nobody talks.
- During a call the CRM is as large as the screen can show whole, with the contact, the last words and the controls beside it. On a phone the last words come right under the CRM, and the controls stay in reach.
- The agent's words appear in time with its voice, never all at once.
- After a call, show the record of it: the contact and the full log. No praise, no questions.
- Motion only shows a real change. Keep each under 250ms, and off under `prefers-reduced-motion`.

## Voice & Wording

- The readers are hiring reviewers. Professional, plain and calm, never chatty or cute.
- Say what happened, then what is needed: "Austin is in. Should I save it?"
- Buttons say what they do: `Start talking`, `Start without a microphone`, `End call`, `View in EspoCRM`.
- Never claim something that has not happened. No "Oops", no exclamation marks, no slogans.
- An error says what went wrong and what to do next: "The microphone is blocked. Please allow it in your browser, or start without a microphone."
- The start screen always says that Jot is an AI, who processes the voice, and that the CRM is a public demo, so the caller should use sample details.
- Sample people are made up, with `example.com` emails.

## Never

- A second picture, stock photos, illustrations, icons for decoration, emoji
- Bright flat backgrounds, gradients as decoration, glowing orbs, glass
- Rounded card grids, pill badges, tilted cards, stamps
- Orange accents, or anything that copies the Cedric site, its name or its logo
