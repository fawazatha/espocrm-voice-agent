import { useId, useState } from "react";
import type { KeyboardEvent, SubmitEvent } from "react";

import { Button } from "../button";

interface TextFormProps {
  label: string;
  sendLabel: string;
  maxLength: number;
  onSend: (text: string) => void;
}

export function TextForm({ label, sendLabel, maxLength, onSend }: TextFormProps) {
  const fieldId = useId();
  const [text, setText] = useState("");

  const send = () => {
    if (text.trim()) {
      onSend(text.trim());
      setText("");
    }
  };
  const handleSubmit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    send();
  };
  const handleKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter also picks a suggestion while writing in languages such as Japanese.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send();
    }
  };

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-2">
      <label htmlFor={fieldId} className="text-[13px] text-quiet">
        {label}
      </label>

      <div className="flex gap-2">
        <textarea
          id={fieldId}
          rows={1}
          maxLength={maxLength}
          value={text}
          autoFocus
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKey}
          className="min-h-11 w-full min-w-0 flex-1 resize-none rounded-control border border-line bg-card px-3.5 py-2.5 text-base leading-normal focus:border-ink focus:outline-none"
        />

        <Button type="submit">{sendLabel}</Button>
      </div>
    </form>
  );
}
