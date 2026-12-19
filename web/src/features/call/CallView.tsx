import { useEffect, useState } from "react";

import { CardLines } from "@/features/CardLines";
import { CallPage, Logo, StepTitle, Timer } from "@/foundations";
import {
  CallControls,
  ContactCard,
  CrmFrame,
  SavedMark,
  TextForm,
  Transcript,
  VoiceLine,
} from "@/foundations/blocks";
import { BRAND_NAME } from "@/shared/brand.ts";
import { callLength, savedTime } from "@/shared/clock.ts";

import { CALL_COPY } from "./copy";
import type { CurrentCall } from "./use-call";

const MAX_TYPED_CHARACTERS = 1000;
const VOICE_NAMES = { caller: CALL_COPY.caller, agent: BRAND_NAME };

function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

function sentence(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

interface CallViewProps {
  call: CurrentCall;
}

export function CallView({ call }: CallViewProps) {
  const { state, hasMicrophone, isMuted } = call;
  const [isTyping, setIsTyping] = useState(!hasMicrophone);
  const now = useNow();
  const savedAt = state.isCardSaved ? state.lastSaved?.savedAt : undefined;
  const listeningLabel = isMuted ? CALL_COPY.muted : CALL_COPY.listening;

  return (
    <CallPage
      header={
        <>
          <Logo name={BRAND_NAME} />

          <StepTitle>{state.step ? sentence(state.step) : ""}</StepTitle>

          <Timer>{callLength(state.startedAt ? now - state.startedAt : 0)}</Timer>
        </>
      }
      view={
        <CrmFrame
          label={CALL_COPY.viewLabel}
          waitingText={CALL_COPY.opening}
          subscribe={call.pictures.subscribe}
        />
      }
      card={
        <ContactCard
          title={state.isCardSaved ? CALL_COPY.savedContact : CALL_COPY.newContact}
          mark={savedAt && <SavedMark label={CALL_COPY.saved} time={savedTime(savedAt)} />}
        >
          <CardLines lines={state.cardLines} isComplete={state.isCardSaved} />
        </ContactCard>
      }
      words={
        <Transcript
          label={CALL_COPY.transcript}
          lines={state.lines.map((line) => ({
            id: line.number,
            name: line.speaker === "caller" ? CALL_COPY.caller : BRAND_NAME,
            text: line.text,
            isCaller: line.speaker === "caller",
            isBeingSaid: line.number === state.lineBeingSaid,
          }))}
          hearing={state.hearing ? { name: CALL_COPY.caller, text: state.hearing } : null}
          readProgress={call.readProgress}
        />
      }
      voice={
        <VoiceLine
          readLevels={call.readLevels}
          names={VOICE_NAMES}
          idleLabel={hasMicrophone && state.phase === "live" ? listeningLabel : CALL_COPY.waiting}
        />
      }
      controls={
        <>
          {isTyping && (
            <TextForm
              label={CALL_COPY.message}
              sendLabel={CALL_COPY.send}
              maxLength={MAX_TYPED_CHARACTERS}
              onSend={call.sendTyped}
            />
          )}

          <CallControls
            labels={CALL_COPY}
            hasMicrophone={hasMicrophone}
            isMuted={isMuted}
            isTyping={isTyping}
            onMute={call.toggleMute}
            onType={() => setIsTyping(!isTyping)}
            onEnd={call.end}
          />
        </>
      }
    />
  );
}
