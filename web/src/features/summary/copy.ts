import { BRAND_NAME } from "@/shared/brand.ts";
import type { EndReason } from "@/shared/events.ts";

interface EndedText {
  title: string;
  body: string;
}

export const SUMMARY_COPY = {
  savedTitle: "Contact saved",
  savedCard: "Contact",
  unsavedCard: "Contact not saved",
  saved: "Saved",
  view: "View in EspoCRM",
  again: "New call",
  unsavedAfter: "Another contact was started after this one and was not saved.",
  log: "Call log",
  caller: "You",
  crm: "CRM",
};

// Shown under "Contact saved" when the call did not end by choice.
export const EARLY_END_COPY: Partial<Record<EndReason, string>> = {
  time_limit: "The call reached its ten-minute limit.",
  error: "The call ended early because of an unexpected error.",
  connection_lost: "The call ended early because the connection was lost.",
};

export const ENDED_COPY: Record<EndReason, EndedText> = {
  caller: {
    title: "Call ended",
    body: "No contact was saved.",
  },
  time_limit: {
    title: "Time limit reached",
    body: "Calls are limited to ten minutes. No contact was saved.",
  },
  busy: {
    title: "Another call is in progress",
    body: `${BRAND_NAME} handles one call at a time. Please try again in a few minutes.`,
  },
  crm_unavailable: {
    title: "EspoCRM is unavailable",
    body: "The public demo is not responding. Please try again in a minute.",
  },
  error: {
    title: "The call ended unexpectedly",
    body: "Something went wrong on the server. No contact was saved. Please start a new call.",
  },
  connection_lost: {
    title: "Connection lost",
    body: "Please check your internet connection and start a new call. Your last request may not have been completed.",
  },
};
