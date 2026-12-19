import type { ReactNode } from "react";

interface TextProps {
  children: ReactNode;
}

export function HeroTitle({ children }: TextProps) {
  return (
    <h1 className="max-w-[11em] text-[clamp(42px,5.4vw,82px)] leading-[0.98] font-[550] tracking-[-0.04em] text-balance">
      {children}
    </h1>
  );
}

export function PageTitle({ children }: TextProps) {
  return (
    <h1 className="text-[clamp(32px,3vw,44px)] leading-[1.08] font-[550] tracking-[-0.035em] text-balance">
      {children}
    </h1>
  );
}

export function StepTitle({ children }: TextProps) {
  return <h2 className="text-[15px] text-quiet">{children}</h2>;
}

export function Body({ children }: TextProps) {
  return <p className="max-w-[34em] text-[17px] leading-normal text-balance">{children}</p>;
}

export function Note({ children }: TextProps) {
  return <p className="max-w-[58em] text-[13px] leading-[1.55] text-pretty">{children}</p>;
}

export function Notice({ children }: TextProps) {
  return (
    <p
      role="alert"
      className="max-w-[34em] rounded-control bg-card px-4 py-3 text-[15px] leading-normal text-ink"
    >
      {children}
    </p>
  );
}

export function Timer({ children }: TextProps) {
  return (
    <span role="timer" className="text-[15px] text-quiet tabular-nums">
      {children}
    </span>
  );
}
