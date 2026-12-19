import type { ReactNode } from "react";

const SHAPE =
  "inline-flex min-h-11 items-center justify-center rounded-control px-5 text-[15px] font-medium tracking-[-0.01em] whitespace-nowrap transition-colors duration-150";
const LOOKS = {
  primary: "bg-ink text-light hover:bg-ink-soft",
  plain: "border border-line bg-card text-ink hover:border-quiet aria-pressed:border-ink",
  // The two for use on the picture.
  light: "bg-light text-ink hover:bg-line",
  text: "text-light underline-offset-4 hover:underline",
};

interface ButtonProps {
  children: ReactNode;
  look?: keyof typeof LOOKS;
  type?: "button" | "submit";
  isDisabled?: boolean;
  isPressed?: boolean;
  onClick?: () => void;
}

export function Button({
  children,
  look = "plain",
  type = "button",
  isDisabled = false,
  isPressed,
  onClick,
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={isDisabled}
      aria-pressed={isPressed}
      onClick={onClick}
      className={`${SHAPE} ${LOOKS[look]} disabled:opacity-60`}
    >
      {children}
    </button>
  );
}

interface ButtonLinkProps {
  children: ReactNode;
  href: string;
}

export function ButtonLink({ children, href }: ButtonLinkProps) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className={`${SHAPE} ${LOOKS.primary}`}>
      {children}
    </a>
  );
}
