import type { MicrophoneProblem } from "@/audio/microphone";
import { Body, Button, HeroPage, HeroTitle, HintList, Logo, Note, Notice } from "@/foundations";
import { BRAND_NAME } from "@/shared/brand.ts";

import { MICROPHONE_COPY, START_COPY } from "./copy";

interface StartViewProps {
  isStarting: boolean;
  problem: MicrophoneProblem | null;
  onTalk: () => void;
  onType: () => void;
}

export function StartView({ isStarting, problem, onTalk, onType }: StartViewProps) {
  return (
    <HeroPage
      header={<Logo name={BRAND_NAME} />}
      title={<HeroTitle>{START_COPY.title}</HeroTitle>}
      intro={<Body>{START_COPY.intro}</Body>}
      notice={problem && <Notice>{MICROPHONE_COPY[problem]}</Notice>}
      actions={
        <>
          <Button look="light" isDisabled={isStarting} onClick={onTalk}>
            {START_COPY.talk}
          </Button>

          <Button look="text" isDisabled={isStarting} onClick={onType}>
            {START_COPY.type}
          </Button>
        </>
      }
      footer={
        <>
          <HintList title={START_COPY.hintsTitle} hints={START_COPY.hints} />

          <Note>{START_COPY.disclosure}</Note>
        </>
      }
    />
  );
}
