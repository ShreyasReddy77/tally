const PATHS = {
  tally: "M4 3v14M8 3v14M12 3v14M16 3v14M1.5 14.5l17-9",
  spark: "M9 3.5l1.7 4.8L15.5 10l-4.8 1.7L9 16.5l-1.7-4.8L2.5 10l4.8-1.7zM16 2.5v4M14 4.5h4",
  back: "M12 4l-6 6 6 6",
  again: "M4 4v4h4M4.6 8A6.5 6.5 0 1 1 3.5 11.5",
  receipt: "M5 2.5h10v15l-2-1.5-1.5 1.5-1.5-1.5-1.5 1.5L7 16l-2 1.5zM8 7h4M8 10.5h4",
  expand: "M12 3h5v5M17 3l-6 6M8 17H3v-5M3 17l6-6",
  forward: "M8 4l6 6-6 6",
  pause: "M7 4.5v11M13 4.5v11",
  play: "M6.5 4l9 6-9 6z",
  close: "M5 5l10 10M15 5L5 15",
};

export function Icon({ name }: { name: keyof typeof PATHS }) {
  return (
    <svg
      viewBox="0 0 20 20"
      className="size-[1.1em] shrink-0 fill-none stroke-[1.7] stroke-current"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
