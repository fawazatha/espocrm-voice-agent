export interface CallLogRow {
  id: string;
  time: string;
  source: string;
  text: string;
  look: "caller" | "agent" | "crm" | "saved";
}

const LOOKS = {
  caller: "text-ink",
  agent: "text-ink",
  crm: "text-quiet",
  saved: "font-medium text-done",
};

interface CallLogProps {
  title: string;
  length: string;
  rows: CallLogRow[];
}

export function CallLog({ title, length, rows }: CallLogProps) {
  return (
    <section>
      <div className="flex items-baseline justify-between gap-4 pb-4">
        <h2 className="text-[21px] font-[550] tracking-[-0.03em]">{title}</h2>

        <span className="text-[15px] text-quiet tabular-nums">{length}</span>
      </div>

      <ol
        aria-label={title}
        tabIndex={0}
        className="max-h-[calc(100dvh-250px)] min-h-80 overflow-y-auto border-b border-line"
      >
        {rows.map((row) => (
          <li
            key={row.id}
            className="grid grid-cols-[2.8em_2.8em_minmax(0,1fr)] gap-x-4 border-t border-line py-3 text-[15px] leading-normal"
          >
            <span className="text-quiet tabular-nums">{row.time}</span>

            <span className="text-quiet">{row.source}</span>

            <span className={`exact-letters wrap-anywhere ${LOOKS[row.look]}`}>{row.text}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
