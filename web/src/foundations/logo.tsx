interface LogoProps {
  name: string;
}

export function Logo({ name }: LogoProps) {
  return <span className="text-[22px] leading-none font-semibold tracking-[-0.045em]">{name}</span>;
}
