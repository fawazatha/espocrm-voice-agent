# Foundations: Reference Guide (`web/src/foundations/`)

`web/src/foundations/` is the single source of truth for the tokens, typography, layout primitives and reusable blocks of the Jot web page. It has zero imports from `web/src/features/`, `web/src/audio/` or the network.

When a component is added, renamed or dropped, change its row here in the same piece of work.

## Hard Rules

1. **Never write primitive Tailwind typography outside `web/src/foundations/`.** No `text-sm`, `font-bold`, `tracking-tight` or `leading-snug` in feature files. Use the typography components.
2. **Never write literal colors, shadows, radii or hex codes outside `web/src/foundations/`.** No `bg-green-900`, `border-gray-200`, `rounded-xl` or `#111312`. Every value lives in `web/src/foundations/tokens.css`.
3. **Foundations show state, they never decide it.** A card line is told whether it is pencil or ink. Working that out belongs in `web/src/shared/`.
4. **Keep feature views declarative.** Reusable markup and DOM handling go into `web/src/foundations/blocks/`. Features may use React state and effects for the call itself.
5. **Bundle fonts and assets locally.** Use `@fontsource-variable/inter` and never a font CDN, so the page makes no request to a third party.
6. **Every control works by keyboard and screen reader.** Real `button`, `a` and `label` elements, targets of at least `44px`, and a visible focus ring.

## Component Lookup

### Core Primitives (`@/foundations`)

| Need | Component | Role |
| :--- | :--- | :--- |
| Start screen headline | `HeroTitle` | Weight 550, 42 to 82px, for use on the picture |
| Page title | `PageTitle` | Weight 550, 32 to 44px |
| The current step | `StepTitle` | At the top of a call |
| Body and small copy | `Body`, `Note` | 17px copy, and 13px for the disclosure |
| A problem to act on | `Notice` | White box, read out at once by screen readers |
| Call timer | `Timer` | Tabular figures, so the digits do not jump |
| Actions | `Button`, `ButtonLink` | `primary` is solid ink, `plain` has a thin border, `light` and `text` are for the picture |
| Page layouts | `HeroPage`, `SplitPage`, `CallPage` | The picture for the start, two columns for the summary, the CRM beside the contact for a call |
| Small layout | `Stack`, `Cluster` | Spacing |
| Things to try | `HintList` | The row at the foot of the start screen |
| Name | `Logo` | The wordmark |

### Interactive Blocks (`@/foundations/blocks`)

| Need | Component | Role |
| :--- | :--- | :--- |
| The contact | `ContactCard` | Title, lines and saved mark. `isFramed` lays it on the picture |
| One detail on the card | `CardLine` | Label, value and state: `empty`, `pencil` or `ink`. Shows a struck-out old value |
| Saved mark | `SavedMark` | Green check with the save time |
| Who is talking | `VoiceLine` | A thin line, driven by the levels of the caller and the agent |
| Live CRM | `CrmFrame` | The live picture, with a message on the wall until the first one comes |
| Last words | `Transcript` | What was said, with the words still being heard |
| A line as it is said | `SpokenText` | Writes the agent's words out in time with the voice |
| After the call | `CallLog` | Every line and every CRM step, with the time |
| Call controls | `CallControls` | `Mute`, `Type` and `End call` |
| Typed input | `TextForm` | Messages during a call |

`web/src/features/CardLines.tsx` fills a card from the call's own lines and is shared by the call and summary screens.
