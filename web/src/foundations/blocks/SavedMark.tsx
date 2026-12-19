interface SavedMarkProps {
  label: string;
  time: string;
}

export function SavedMark({ label, time }: SavedMarkProps) {
  return (
    <p className="arrives flex items-center gap-1.5 text-[13px] text-quiet">
      <svg aria-hidden="true" viewBox="0 0 16 16" className="size-4">
        <path
          d="M3 8.5l3.2 3.2L13 4.8"
          fill="none"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="stroke-done"
        />
      </svg>

      <strong className="font-medium text-done">{label}</strong>

      <span>{time}</span>
    </p>
  );
}
