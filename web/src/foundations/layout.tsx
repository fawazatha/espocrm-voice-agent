import type { ReactNode } from "react";

interface SlotProps {
  children: ReactNode;
}

export function Stack({ children }: SlotProps) {
  return <div className="flex min-w-0 flex-col gap-7">{children}</div>;
}

export function Cluster({ children }: SlotProps) {
  return <div className="flex flex-wrap gap-2.5">{children}</div>;
}

interface HeroPageProps {
  header: ReactNode;
  title: ReactNode;
  intro: ReactNode;
  notice?: ReactNode;
  actions: ReactNode;
  footer: ReactNode;
}

/**
 * One screen filled by the picture, with a single thing to read and a single thing to do.
 */
export function HeroPage({ header, title, intro, notice, actions, footer }: HeroPageProps) {
  return (
    <div className="wall-page flex min-h-dvh flex-col px-5 py-7 text-light lg:px-12 lg:py-9">
      <header>{header}</header>

      <main className="flex flex-1 flex-col items-center justify-center gap-6 py-14 text-center lg:pb-28">
        {title}

        {intro}

        {notice}

        <div className="flex flex-wrap justify-center gap-2 pt-2">{actions}</div>
      </main>

      <footer className="mx-auto flex w-full max-w-[1400px] flex-col items-center gap-6 text-center">
        {footer}
      </footer>
    </div>
  );
}

interface SplitPageProps {
  header: ReactNode;
  left: ReactNode;
  right: ReactNode;
}

/**
 * Two columns side by side, one above the other when there is no room for both.
 */
export function SplitPage({ header, left, right }: SplitPageProps) {
  return (
    <div className="mx-auto flex min-h-dvh max-w-[1400px] flex-col gap-12 px-5 py-7 lg:gap-20 lg:px-12 lg:py-9">
      <header>{header}</header>

      <main className="grid items-start gap-x-20 gap-y-14 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <div className="min-w-0">{left}</div>

        <div className="min-w-0">{right}</div>
      </main>
    </div>
  );
}

interface CallPageProps {
  header: ReactNode;
  view: ReactNode;
  card: ReactNode;
  words: ReactNode;
  voice: ReactNode;
  controls: ReactNode;
}

/**
 * The CRM is as large as the screen can show whole. On a narrow one everything stacks, with the last
 * words right under the CRM, and the controls stay at the bottom so they are always in reach.
 */
export function CallPage({ header, view, card, words, voice, controls }: CallPageProps) {
  return (
    <div className="call-size mx-auto flex min-h-dvh flex-col gap-4 px-4 pt-4 lg:h-dvh lg:px-6 lg:pb-6">
      <header className="flex min-h-9 items-center justify-between gap-4">{header}</header>

      <main className="flex flex-1 flex-col gap-5 lg:min-h-0 lg:flex-row lg:gap-12">
        <div className="crm-size min-w-0 shrink-0">{view}</div>

        <div className="flex flex-1 flex-col gap-5 lg:min-w-[360px] lg:gap-7">
          <div className="max-lg:order-2 lg:max-h-[55%] lg:overflow-y-auto">{card}</div>

          <div className="flex flex-col max-lg:order-1 lg:min-h-0 lg:flex-1">{words}</div>

          <div className="sticky bottom-0 -mx-4 mt-auto flex flex-col gap-4 bg-paper px-4 pb-4 max-lg:order-3 lg:static lg:mx-0 lg:p-0">
            {voice}

            {controls}
          </div>
        </div>
      </main>
    </div>
  );
}

interface HintListProps {
  title: string;
  hints: string[];
}

export function HintList({ title, hints }: HintListProps) {
  return (
    <div className="flex flex-wrap justify-center gap-x-8 gap-y-2 text-[15px]">
      <span className="font-medium">{title}</span>

      {hints.map((hint) => (
        <span key={hint} className="opacity-85">
          {hint}
        </span>
      ))}
    </div>
  );
}
