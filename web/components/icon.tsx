const PATHS = {
  tally: "M4 3v14M8 3v14M12 3v14M16 3v14M1.5 14.5l17-9",
  back: "M12 4l-6 6 6 6",
  again: "M4 4v4h4M4.6 8A6.5 6.5 0 1 1 3.5 11.5",
  expand: "M12 3h5v5M17 3l-6 6M8 17H3v-5M3 17l6-6",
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
