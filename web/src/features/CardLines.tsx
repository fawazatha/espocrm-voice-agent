import { CardLine } from "@/foundations/blocks";
import { linesToShow } from "@/shared/card-lines.ts";
import type { CardLineData } from "@/shared/events.ts";

const STATE_LABELS = { empty: undefined, pencil: "Heard", ink: "On form" };

interface CardLinesProps {
  lines: CardLineData[];
  // Shows only the details given, without empty lines or progress labels.
  isComplete?: boolean;
}

export function CardLines({ lines, isComplete = false }: CardLinesProps) {
  return linesToShow(lines, isComplete).map((line) => (
    <CardLine
      key={line.name}
      label={line.label}
      value={line.value}
      state={line.state}
      stateLabel={isComplete ? undefined : STATE_LABELS[line.state]}
      oldValue={line.oldValue}
    />
  ));
}
