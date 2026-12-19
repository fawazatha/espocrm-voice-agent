export type CardLineState = "empty" | "pencil" | "ink";

const VALUES = {
  empty: "text-quiet",
  pencil: "text-quiet",
  ink: "font-medium text-ink",
};

interface CardLineProps {
  label: string;
  value: string;
  state: CardLineState;
  // The state in words, so it is never told by color alone.
  stateLabel?: string;
  oldValue?: string | null;
}

export function CardLine({ label, value, state, stateLabel, oldValue }: CardLineProps) {
  return (
    <div
      className={`flex min-h-11 items-baseline gap-3 border-t border-line py-2.5 text-[15px] leading-normal ${state === "empty" ? "max-lg:hidden" : ""}`}
    >
      <dt className="w-[6em] shrink-0 text-quiet">{label}</dt>

      <dd className="flex min-w-0 flex-1 items-baseline gap-3">
        <span
          className={`exact-letters min-w-0 flex-1 wrap-anywhere transition-colors duration-200 ${VALUES[state]}`}
        >
          {oldValue && <del className="mr-2 font-normal text-quiet">{oldValue}</del>}
          {/* A blank keeps an empty line as tall as a written one. */}
          {value || "\u00a0"}
        </span>

        {stateLabel && <span className="shrink-0 text-[13px] text-quiet">{stateLabel}</span>}
      </dd>
    </div>
  );
}
