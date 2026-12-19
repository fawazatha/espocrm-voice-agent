import type { CardLineData } from "./events.ts";

export interface ShownCardLine {
  name: string;
  label: string;
  value: string;
  state: "empty" | "pencil" | "ink";
  oldValue: string | null;
}

// Always on the card, so people can see what they could say next.
const USUAL_LINES = [
  { name: "first_name", label: "First name" },
  { name: "last_name", label: "Last name" },
  { name: "email", label: "Email" },
  { name: "phone", label: "Phone" },
];

function shown(line: CardLineData): ShownCardLine {
  return {
    name: line.name,
    label: line.label,
    value: line.value,
    state: line.state,
    oldValue: line.old_value,
  };
}

export function linesToShow(lines: CardLineData[], isComplete: boolean): ShownCardLine[] {
  if (isComplete) {
    return lines.map(shown);
  }

  const usual = USUAL_LINES.map((usualLine) => {
    const given = lines.find((line) => line.name === usualLine.name);
    return given
      ? shown(given)
      : { ...usualLine, value: "", state: "empty" as const, oldValue: null };
  });
  const usualNames = new Set(USUAL_LINES.map((line) => line.name));
  const others = lines.filter((line) => !usualNames.has(line.name)).map(shown);
  return [...usual, ...others];
}
