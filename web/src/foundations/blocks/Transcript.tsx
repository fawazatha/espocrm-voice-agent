import { useEffect, useRef } from "react";

import type { SpeechProgress } from "@/shared/spoken.ts";

import { SpokenText } from "./SpokenText";

export interface TranscriptLine {
  id: number;
  name: string;
  text: string;
  isCaller: boolean;
  isBeingSaid: boolean;
}

interface TranscriptProps {
  label: string;
  lines: TranscriptLine[];
  // Words still being said, which may yet change.
  hearing: { name: string; text: string } | null;
  readProgress: () => SpeechProgress;
}

export function Transcript({ label, lines, hearing, readProgress }: TranscriptProps) {
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.parentElement?.scrollTo({ top: end.current.offsetTop });
  }, [lines, hearing]);

  return (
    <div
      role="log"
      aria-label={label}
      tabIndex={0}
      className="relative flex flex-1 flex-col gap-4 overflow-y-auto text-[15px] leading-normal max-lg:h-36 max-lg:flex-none lg:text-base"
    >
      {lines.map((line) => (
        <p key={line.id} className={line.isCaller ? "text-quiet" : ""}>
          <span className="block text-[13px] text-quiet">{line.name}</span>
          {line.isBeingSaid ? (
            <SpokenText text={line.text} readProgress={readProgress} />
          ) : (
            line.text
          )}
        </p>
      ))}

      {hearing && (
        <p aria-hidden="true" className="text-quiet">
          <span className="block text-[13px]">{hearing.name}</span>
          {hearing.text}
        </p>
      )}

      <div ref={end} />
    </div>
  );
}
