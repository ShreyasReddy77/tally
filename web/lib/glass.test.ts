import assert from "node:assert/strict";
import { test } from "node:test";
import { onScreen, throughGlass } from "./glass.ts";

const lens = { half: 640, flat: 250 };

test("the middle of the glass is flat", () => {
  assert.equal(throughGlass(200, lens), 200);
  assert.equal(onScreen(-200, lens), -200);
});

test("a card's link sits where the glass shows the card", () => {
  for (const seen of [-600, -420, 260, 500, 640])
    assert.ok(Math.abs(onScreen(throughGlass(seen, lens), lens) - seen) < 0.001);
});

test("a card the glass cannot show is off the screen", () => {
  assert.ok(onScreen(900, lens) > lens.half);
});
