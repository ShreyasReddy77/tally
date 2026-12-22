import assert from "node:assert/strict";
import { test } from "node:test";
import { onScreen, seenOutline, throughGlass } from "./glass.ts";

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

/** The even-odd rule, as the browser uses it for a clip path. */
function inside(outline: [number, number][], x: number, y: number) {
  return outline.reduce((within, [ax, ay], index) => {
    const [bx, by] = outline.at(index - 1) ?? [ax, ay];
    return ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax ? !within : within;
  }, false);
}

// Screen width, then the card's width and the row's `flat` and `pitch` as sample-row.tsx gives them there.
for (const [screen, width, flat, pitch] of [
  [320, 234, 126, 258],
  [360, 263, 142, 287],
  [390, 285, 154, 309],
  [768, 350, 189, 379],
  [1024, 350, 215, 397],
  [1280, 350, 269, 415],
  [1920, 350, 403, 440],
] as const)
  test(`at ${screen} px a tap opens the card the glass shows there, and no other`, () => {
    const lens = { half: screen / 2, flat };
    const card = { width, height: width * 1.36 };
    for (let offset = 0; offset < pitch; offset += 17) {
      const places = [-4, -3, -2, -1, 0, 1, 2, 3, 4].map((slot) => slot * pitch - offset);
      const hidden = places.filter((place) => Math.abs(place) - width / 2 > throughGlass(lens.half, lens));
      for (const place of hidden) assert.equal(new Set(seenOutline(place, card, lens).map(([x]) => x)).size, 1);
      for (let x = 1 - lens.half; x < lens.half; x += 5) {
        const shown = places.findIndex((place) => Math.abs(throughGlass(x, lens) - place) < width / 2 - 1);
        const opened = places.flatMap((place, index) => (inside(seenOutline(place, card, lens), x, 0) ? [index] : []));
        assert.ok(opened.length <= 1, `two links at ${x}, row at ${offset}`);
        if (shown >= 0) assert.deepEqual(opened, [shown], `at ${x}, row at ${offset}`);
      }
    }
  });
