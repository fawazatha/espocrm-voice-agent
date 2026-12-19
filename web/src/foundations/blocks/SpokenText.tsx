import { useEffect, useState } from "react";

import type { SpeechProgress } from "@/shared/spoken.ts";
import { wordsSaid } from "@/shared/spoken.ts";

interface SpokenTextProps {
  text: string;
  readProgress: () => SpeechProgress;
}

/**
 * A line written out word by word while it is said. The words to come keep their place, so the
 * lines above do not jump.
 */
export function SpokenText({ text, readProgress }: SpokenTextProps) {
  const [count, setCount] = useState(0);
  const words = text.split(" ");

  useEffect(() => {
    let frame = 0;
    const follow = () => {
      setCount(wordsSaid(text.split(" "), readProgress()));
      frame = requestAnimationFrame(follow);
    };

    frame = requestAnimationFrame(follow);
    return () => cancelAnimationFrame(frame);
  }, [text, readProgress]);

  return (
    <>
      {words.slice(0, count).join(" ")}
      <span className="invisible"> {words.slice(count).join(" ")}</span>
    </>
  );
}
