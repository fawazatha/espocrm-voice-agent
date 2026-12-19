# Foundations: Reference Guide (`web/src/foundations/`)

`web/src/foundations/` is the single source of truth for the **Contact Card** tokens, typography, layout primitives and reusable blocks of the Jot web page. It has zero imports from `web/src/features/`, `web/src/audio/` or the network.

**Status: planned.** None of these components exist yet. When one is built, renamed or dropped, change its row here in the same piece of work.

## Hard Rules

1. **Never write primitive Tailwind typography outside `web/src/foundations/`.** No `text-sm`, `font-bold`, `tracking-tight` or `leading-snug` in feature files. Use the typography components.
2. **Never write literal colors, shadows, radii or hex codes outside `web/src/foundations/`.** No `bg-pink-300`, `border-blue-800`, `rounded-xl` or `#1C2B9A`. Every value lives in `web/src/foundations/tokens.css`.
3. **Foundations show state, they never decide it.** A card line is told whether it is pencil or ink. Working that out belongs in `web/src/shared/`.
4. **Keep feature views declarative.** Reusable markup and DOM handling go into `web/src/foundations/blocks/`. Features may use React state and effects for the call itself.
5. **Bundle fonts and assets locally.** Use `@fontsource-variable/atkinson-hyperlegible-next` and never a font CDN, so the page makes no request to a third party.
6. **Every control works by keyboard and screen reader.** Real `button`, `a` and `label` elements, targets of at least `44px`, and a visible focus ring.

## Component Lookup

### Core Primitives (`@/foundations`)

| Need | Component | Role |
| :--- | :--- | :--- |
| Page title | `PageTitle` | Weight 800, tight tracking, 42 to 78px by screen width |
| Small heading | `SectionTitle` | Card titles and the feedback question |
| Body and small copy | `Body`, `Note` | 17 to 22px copy, and 16px for the disclosure |
| Call timer | `Timer` | Tabular figures, so the digits do not jump |
| Actions | `Button`, `ButtonLink` | `primary` is solid ink, `plain` is a `2px` ink outline |
| Layout | `Desk`, `Stack`, `Cluster`, `Rule` | Pink page ground, spacing, and the `2px` ink line |
| Name and mark | `Logo` | The card mark with the wordmark |

### Interactive Blocks (`@/foundations/blocks`)

| Need | Component | Role |
| :--- | :--- | :--- |
| The contact card | `ContactCard` | White card with the cut corner and red top rule. Holds the lines and the stamp |
| One detail on the card | `CardLine` | Label, value and state: `empty`, `pencil` or `ink`. Shows a struck-out old value |
| Saved mark | `Stamp` | Red stamp with the save time |
| Who is talking | `VoiceLine` | The written line, driven by an audio level from 0 to 1 |
| Live CRM | `CrmFrame` | Ink border around the live picture, with its waiting and lost-connection states |
| Last words | `Transcript` | The latest lines from Jot and the caller. New lines are announced politely to screen readers |
| Call controls | `CallControls` | `Mute`, `Type` and `End call` |
| Typed input | `MessageBox` | For people without a microphone |
| Feedback | `FeedbackForm` | One question and a text box on the saved screen |
