import { useEffect, useRef, useState } from "react";

const POINTS = 72;
const WIDTH = 360;
const HEIGHT = 44;
const MIDDLE = HEIGHT / 2;
// Speech averages far below full volume, so it is drawn larger than it is.
const GAIN = 5;
const QUIET = 0.012;
// How long a speaker's name stays after their last sound, so it does not flicker between words.
const NAME_HOLD_MS = 500;

export interface VoiceLevels {
  caller: number;
  agent: number;
}

type Speaker = keyof VoiceLevels | null;

interface VoiceLineProps {
  readLevels: () => VoiceLevels;
  names: Record<keyof VoiceLevels, string>;
  idleLabel: string;
}

function pathThrough(heights: number[]): string {
  const step = WIDTH / (POINTS - 1);
  return heights
    .map((height, index) => `${index === 0 ? "M" : "L"}${(index * step).toFixed(1)} ${height.toFixed(1)}`)
    .join("");
}

/**
 * A thin line that moves with whoever is talking, and lies flat when nobody is.
 */
export function VoiceLine({ readLevels, names, idleLabel }: VoiceLineProps) {
  const line = useRef<SVGPathElement>(null);
  const [speaker, setSpeaker] = useState<Speaker>(null);

  useEffect(() => {
    const isStill = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const heights = new Array<number>(POINTS).fill(MIDDLE);
    let frame = 0;
    let beat = 0;
    let current: Speaker = null;
    let lastSoundAt = 0;

    const draw = (now: number) => {
      const levels = readLevels();
      const loudest: Speaker = levels.agent >= levels.caller ? "agent" : "caller";
      const level = levels[loudest];
      if (level > QUIET) {
        current = loudest;
        lastSoundAt = now;
      } else if (now - lastSoundAt > NAME_HOLD_MS) {
        current = null;
      }

      setSpeaker(current);
      beat += 1;
      if (!isStill && beat % 2 === 0) {
        const direction = beat % 4 === 0 ? 1 : -1;
        const swing = level > QUIET ? Math.min(1, level * GAIN) * (MIDDLE - 3) : 0;
        heights.shift();
        heights.push(MIDDLE + direction * swing);
        line.current?.setAttribute("d", pathThrough(heights));
      }

      frame = requestAnimationFrame(draw);
    };

    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [readLevels]);

  return (
    <div className="flex items-center gap-4 border-t border-line pt-3">
      <span className="w-[4.5em] shrink-0 text-[15px] font-medium">
        {speaker ? names[speaker] : idleLabel}
      </span>

      <svg
        aria-hidden="true"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        preserveAspectRatio="none"
        className="h-8 min-w-0 flex-1"
      >
        <path
          ref={line}
          d={`M0 ${MIDDLE}H${WIDTH}`}
          fill="none"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
          vectorEffect="non-scaling-stroke"
          className={speaker === "caller" ? "stroke-quiet" : "stroke-ink"}
        />
      </svg>
    </div>
  );
}
