import assert from "node:assert/strict";
import { test } from "node:test";

import { callLog, callReducer, NO_CALL } from "../src/shared/call-state.ts";
import type { CallState } from "../src/shared/call-state.ts";
import { linesToShow } from "../src/shared/card-lines.ts";
import { callLength } from "../src/shared/clock.ts";
import type { CardLineData, ServerEvent } from "../src/shared/events.ts";
import { pictureWidth } from "../src/shared/picture.ts";
import { Downsampler, fromPcm, toPcm } from "../src/shared/sound.ts";
import { wordsSaid } from "../src/shared/spoken.ts";

const PRIYA: CardLineData = {
  name: "first_name",
  label: "First name",
  value: "Priya",
  state: "ink",
  old_value: null,
};
const SAVED = { name: "Priya", url: "https://demo.us.espocrm.com/#Contact/view/1" };

function after(events: ServerEvent[], from: CallState = NO_CALL): CallState {
  return events.reduce(
    (state, event, index) => callReducer(state, { type: "server", event, at: index + 1 }),
    from,
  );
}

test("a line sent again replaces the earlier one", () => {
  const state = after([
    { type: "line", number: 1, speaker: "agent", text: "Opening the contact form now.", cut_off: false },
    { type: "line", number: 1, speaker: "agent", text: "Opening the... (cut off)", cut_off: true },
    { type: "line", number: 2, speaker: "caller", text: "Wait.", cut_off: false },
  ]);
  assert.deepEqual(
    state.lines.map((line) => line.text),
    ["Opening the... (cut off)", "Wait."],
  );
});

test("the live caption goes once the caller's line is final", () => {
  const talking = after([{ type: "hearing", text: "Add a" }]);
  assert.equal(talking.hearing, "Add a");
  const done = after(
    [{ type: "line", number: 1, speaker: "caller", text: "Add a contact.", cut_off: false }],
    talking,
  );
  assert.equal(done.hearing, "");
});

test("a saved contact is kept when the next one is begun", () => {
  const state = after([
    { type: "card", lines: [PRIYA], saved: SAVED },
    { type: "card", lines: [{ ...PRIYA, value: "Jon", state: "pencil" }], saved: null },
  ]);
  assert.equal(state.isCardSaved, false);
  assert.equal(state.lastSaved?.contact.name, "Priya");
  assert.equal(state.lastSaved?.savedAt, 1);
});

test("nothing counts as saved without a record", () => {
  const state = after([{ type: "card", lines: [PRIYA], saved: null }]);
  assert.equal(state.isCardSaved, false);
  assert.equal(state.lastSaved, null);
});

test("the server's reason for ending is kept when the connection then closes", () => {
  const state = after([
    { type: "ended", reason: "time_limit" },
    { type: "ended", reason: "connection_lost" },
  ]);
  assert.equal(state.endReason, "time_limit");
});

test("an event this page does not know changes nothing", () => {
  const unknown = { type: "something_new" } as unknown as ServerEvent;
  assert.equal(after([unknown]), NO_CALL);
});

test("the usual lines are always there, and a saved card has only real ones", () => {
  const city: CardLineData = { ...PRIYA, name: "city", label: "City", value: "Austin" };
  assert.deepEqual(
    linesToShow([city, PRIYA], false).map((line) => [line.name, line.state]),
    [
      ["first_name", "ink"],
      ["last_name", "empty"],
      ["email", "empty"],
      ["phone", "empty"],
      ["city", "ink"],
    ],
  );
  assert.equal(linesToShow([city], true).length, 1);
});

test("microphone audio keeps its length and level at common sound card rates", () => {
  for (const rate of [48000, 44100, 16000, 8000]) {
    const downsampler = new Downsampler(rate, 16000);
    const output: number[] = [];
    for (let block = 0; block < rate / 100; block += 1) {
      output.push(...downsampler.push(new Float32Array(100).fill(0.5)));
    }

    assert.ok(Math.abs(output.length - 16000) <= 2, `${rate}: ${output.length}`);
    assert.ok(output.every((sample) => Math.abs(sample - 0.5) < 1e-6));
  }
});

test("loud samples are clipped and not wrapped around", () => {
  assert.deepEqual([...toPcm([1.5, -1.5, 0])], [32767, -32767, 0]);
  assert.equal(fromPcm(toPcm([1]))[0], 1);
});

test("the call timer", () => {
  assert.equal(callLength(84_900), "1:24");
  assert.equal(callLength(-5), "0:00");
});

test("an agent line is written out until it has been said or cut off", () => {
  const line = { type: "line", number: 1, speaker: "agent", text: "Hello there." } as const;
  const talking = after([{ ...line, cut_off: false }]);
  assert.equal(talking.lineBeingSaid, 1);
  assert.equal(callReducer(talking, { type: "said" }).lineBeingSaid, null);
  assert.equal(after([{ ...line, cut_off: true }], talking).lineBeingSaid, null);
});

test("words appear in time with the voice", () => {
  const words = "one two three four".split(" ");
  const said = (playedSeconds: number) =>
    wordsSaid(words, { playedSeconds, receivedSeconds: 4, isAllReceived: true });
  assert.deepEqual([said(0), said(0.1), said(2.5), said(4)], [0, 1, 3, 4]);
});

test("a line is not finished early while its sound is still arriving", () => {
  const words = new Array<string>(20).fill("word");
  const progress = { playedSeconds: 0.5, receivedSeconds: 0.5, isAllReceived: false };
  assert.ok(wordsSaid(words, progress) < 4);
});

test("the call log has what was said and what was done, in order", () => {
  const pencil: CardLineData = { ...PRIYA, value: "Pria", state: "pencil", old_value: "Priya" };
  const state = after([
    { type: "line", number: 1, speaker: "caller", text: "Add Priya.", cut_off: false },
    { type: "step", text: "typing details into the form" },
    { type: "card", lines: [{ ...PRIYA, state: "pencil" }], saved: null },
    { type: "card", lines: [PRIYA], saved: null },
    { type: "step", text: null },
    { type: "card", lines: [pencil], saved: null },
    { type: "card", lines: [{ ...PRIYA, value: "Pria" }], saved: null },
    { type: "card", lines: [{ ...PRIYA, value: "Pria" }], saved: { ...SAVED, name: "Pria" } },
  ]);
  assert.deepEqual(
    callLog(state).map((entry) => entry.text),
    [
      "Add Priya.",
      "typing details into the form",
      "First name entered: Priya",
      "First name changed from Priya to Pria",
      "Pria saved to EspoCRM",
    ],
  );
});

test("the picture is as sharp as the screen and no larger", () => {
  assert.equal(pictureWidth(390, 844, 3), 1170);
  assert.ok(pictureWidth(2560, 1310, 1) >= 1460);
  assert.ok(pictureWidth(2560, 1310, 1) <= 1600);
  assert.equal(pictureWidth(200, 400, 1), 400);
});
