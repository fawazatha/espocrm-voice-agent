import type { ReactNode } from "react";

interface ContactCardProps {
  title: string;
  children: ReactNode;
  // Shown beside the title once the contact is in the CRM.
  mark?: ReactNode;
  // Lies on the picture, for a contact that is finished.
  isFramed?: boolean;
}

export function ContactCard({ title, children, mark, isFramed = false }: ContactCardProps) {
  const card = (
    <section className={isFramed ? "w-full max-w-[420px] rounded-control bg-card px-6 py-5 shadow-lifted" : ""}>
      <div className="flex min-h-9 items-baseline justify-between gap-4 pb-1">
        <h2 className="text-[17px] font-[550] tracking-[-0.02em]">{title}</h2>

        {mark}
      </div>

      <dl>{children}</dl>
    </section>
  );

  return isFramed ? (
    <div className="wall grid min-h-[360px] place-items-center rounded-frame p-6">{card}</div>
  ) : (
    card
  );
}
