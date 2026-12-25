/** The small sums that the drawings share. */

export const clamp = (value: number) => Math.min(Math.max(value, 0), 1);
export const mix = (from: number, to: number, at: number) => from + (to - from) * at;
/** 0 before `from`, 1 after `to`, and a soft way between them. */
export const smooth = (from: number, to: number, value: number) => {
  const at = clamp((value - from) / (to - from));
  return at * at * (3 - 2 * at);
};
/** Always the same number, 0 to 1, for the same thing drawn: a card and its page show the same ring. */
export const scatter = (seed: number, part = 1) => {
  const value = Math.sin(seed * 127.1 + part * 311.7) * 43758.5453;
  return value - Math.floor(value);
};
