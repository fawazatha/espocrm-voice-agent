import { CardLines } from "@/features/CardLines";
import {
  Body,
  Button,
  ButtonLink,
  Cluster,
  Logo,
  PageTitle,
  SplitPage,
  Stack,
} from "@/foundations";
import { CallLog, ContactCard, SavedMark } from "@/foundations/blocks";
import type { CallLogRow } from "@/foundations/blocks";
import { BRAND_NAME } from "@/shared/brand.ts";
import type { LogEntry } from "@/shared/call-log.ts";
import { callLog } from "@/shared/call-state.ts";
import type { CallState } from "@/shared/call-state.ts";
import { callLength, savedTime } from "@/shared/clock.ts";

import { EARLY_END_COPY, ENDED_COPY, SUMMARY_COPY } from "./copy";

const SOURCES: Record<LogEntry["kind"], Pick<CallLogRow, "source" | "look">> = {
  caller: { source: SUMMARY_COPY.caller, look: "caller" },
  agent: { source: BRAND_NAME, look: "agent" },
  step: { source: SUMMARY_COPY.crm, look: "crm" },
  detail: { source: SUMMARY_COPY.crm, look: "crm" },
  saved: { source: SUMMARY_COPY.crm, look: "saved" },
};

function capitalized(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function logRows(state: CallState, startedAt: number): CallLogRow[] {
  return callLog(state).map((entry, index) => ({
    id: `${entry.at}-${index}`,
    time: callLength(entry.at - startedAt),
    text: capitalized(entry.text),
    ...SOURCES[entry.kind],
  }));
}

interface SummaryViewProps {
  state: CallState;
  onAgain: () => void;
}

export function SummaryView({ state, onAgain }: SummaryViewProps) {
  const { lastSaved, startedAt, endedAt } = state;
  const ended = ENDED_COPY[state.endReason ?? "error"];
  const earlyEnd = EARLY_END_COPY[state.endReason ?? "error"];
  const hasUnsaved = !state.isCardSaved && state.cardLines.length > 0;
  // The form closed with the call, so nothing on an unsaved card is still on it.
  const unsavedLines = state.cardLines.map((line) => ({
    ...line,
    state: "pencil" as const,
    old_value: null,
  }));

  return (
    <SplitPage
      header={<Logo name={BRAND_NAME} />}
      left={
        <Stack>
          <PageTitle>{lastSaved ? SUMMARY_COPY.savedTitle : ended.title}</PageTitle>

          {!lastSaved && <Body>{ended.body}</Body>}

          {lastSaved && earlyEnd && <Body>{earlyEnd}</Body>}

          {lastSaved && (
            <ContactCard
              title={SUMMARY_COPY.savedCard}
              isFramed
              mark={
                <SavedMark label={SUMMARY_COPY.saved} time={savedTime(lastSaved.savedAt)} />
              }
            >
              <CardLines lines={lastSaved.lines} isComplete />
            </ContactCard>
          )}

          {lastSaved && hasUnsaved && <Body>{SUMMARY_COPY.unsavedAfter}</Body>}

          {!lastSaved && hasUnsaved && (
            <ContactCard title={SUMMARY_COPY.unsavedCard} isFramed>
              <CardLines lines={unsavedLines} isComplete />
            </ContactCard>
          )}

          <Cluster>
            {lastSaved && (
              <ButtonLink href={lastSaved.contact.url}>{SUMMARY_COPY.view}</ButtonLink>
            )}

            <Button look={lastSaved ? "plain" : "primary"} onClick={onAgain}>
              {SUMMARY_COPY.again}
            </Button>
          </Cluster>
        </Stack>
      }
      right={
        startedAt && (
          <CallLog
            title={SUMMARY_COPY.log}
            length={callLength((endedAt ?? startedAt) - startedAt)}
            rows={logRows(state, startedAt)}
          />
        )
      }
    />
  );
}
