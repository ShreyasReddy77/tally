"use client";

import { type CSSProperties, type KeyboardEvent, type ReactNode, useRef } from "react";
import { flushSync } from "react-dom";
import type { FieldName } from "@/lib/api";
import { FIELD_LABELS } from "@/lib/reading";
import { AMOUNTS, addItem, type Draft, type DraftItem, type Notes, readAmount, showAmount } from "@/lib/review";
import { Icon } from "./icon";

const MAX_ITEMS = 100; // the API takes no more, and no longer names
const MAX_NAME_LENGTH = 200;

type Props = {
  draft: Draft;
  /** What the person has to look at. */
  task: string;
  notes: Notes;
  /** While a decision is saved: what is shown stays what was sent. */
  isLocked: boolean;
  onChange: (draft: Draft) => void;
  /** The focus came to a field, or to the item at this place in Tally's reading. */
  onEnter: (field: FieldName, item: number | null) => void;
  onLeave: () => void;
  /** Enter was pressed after the last lit field. */
  onDone: () => void;
};

/** The visitor's copy of a receipt, on the same paper as Tally's reading, with every line open for a correction. */
export function ReviewForm({ draft, task, notes, isLocked, onChange, onEnter, onLeave, onDone }: Props) {
  const form = useRef<HTMLFormElement>(null);

  const changeItem = (key: number, change: Partial<DraftItem>) =>
    onChange({ ...draft, items: draft.items.map((item) => (item.key === key ? { ...item, ...change } : item)) });

  function add() {
    flushSync(() => onChange(addItem(draft)));
    form.current?.querySelector<HTMLElement>("li:last-child [data-name]")?.focus();
  }

  function remove(index: number) {
    flushSync(() => onChange({ ...draft, items: draft.items.filter((_, place) => place !== index) }));
    form.current?.querySelector<HTMLElement>(`li:nth-child(${index + 1}) input, [data-add]`)?.focus();
  }

  /** Enter goes to the next lit field, and never approves. */
  function goOn(event: KeyboardEvent<HTMLFormElement>) {
    if (event.key !== "Enter" || !(event.target instanceof HTMLInputElement) || event.nativeEvent.isComposing) return;
    event.preventDefault();
    const here = event.target;
    const next = [...event.currentTarget.querySelectorAll<HTMLElement>("[data-lit=true]")].find(
      (lit) => here.compareDocumentPosition(lit) & Node.DOCUMENT_POSITION_FOLLOWING,
    );
    if (next) next.focus();
    else onDone();
  }

  return (
    <form
      ref={form}
      autoComplete="off"
      inert={isLocked}
      className="paper review-paper font-[450] font-mono text-mono"
      data-cut="true"
      onKeyDown={goOn}
      onSubmit={(event) => event.preventDefault()}
      onBlur={({ relatedTarget }) => {
        if (!(relatedTarget instanceof Element && relatedTarget.closest(".review-line"))) onLeave();
      }}
    >
      <div className="px-5 pt-4 pb-2 text-center">
        <h2 className="font-semibold uppercase tracking-[0.17em]">Your copy</h2>
        <p className="mt-1 text-balance text-paper-soft">{task}</p>
      </div>
      <fieldset>
        <legend className="float-left w-full">
          <Line notes={notes.list} phase={3} id="items" className="review-heading">
            <span>{FIELD_LABELS.line_items}</span>
          </Line>
        </legend>
        <ul className="clear-both">
          {draft.items.map((item, index) => {
            const itemNotes = notes.items[index] ?? [];
            const id = `item-${item.key}`;
            const said = { "aria-describedby": describedBy(id, itemNotes, notes.list) };
            const label = `Item ${index + 1}`;
            return (
              <li key={item.key} onFocus={() => onEnter("line_items", item.place)}>
                <Line notes={itemNotes} phase={index % 4} id={id} className="review-item">
                  <AmountInput
                    {...said}
                    label={`${label}, quantity`}
                    placeholder="qty"
                    value={item.quantity}
                    isLit={itemNotes.length > 0}
                    onChange={(quantity) => changeItem(item.key, { quantity })}
                  />
                  <input
                    {...said}
                    data-name
                    className="review-input"
                    aria-label={`${label}, name`}
                    placeholder="name"
                    maxLength={MAX_NAME_LENGTH}
                    value={item.name}
                    onChange={(event) => changeItem(item.key, { name: event.target.value })}
                  />
                  <span className="review-price">
                    Rp
                    <AmountInput
                      {...said}
                      label={`${label}, price in Rupiah`}
                      placeholder="price"
                      value={item.price}
                      isLit={itemNotes.length === 0 && notes.list.length > 0}
                      onChange={(price) => changeItem(item.key, { price })}
                    />
                  </span>
                  <button
                    type="button"
                    className="review-remove"
                    aria-label={`Remove ${item.name || label}`}
                    onClick={() => remove(index)}
                  >
                    <Icon name="close" />
                  </button>
                </Line>
              </li>
            );
          })}
        </ul>
        {draft.items.length < MAX_ITEMS && (
          <button type="button" data-add className="review-add" onClick={add}>
            <Icon name="add" />
            Add an item
          </button>
        )}
      </fieldset>
      <div className="mx-5 border-paper-rule border-t border-dashed" />
      <ul className="pb-2">
        {AMOUNTS.map((field, index) => (
          <li key={field} onFocus={() => onEnter(field, null)}>
            <Line
              notes={notes.amounts[field]}
              phase={index % 4}
              id={field}
              className={`review-amount ${field === "total" ? "font-semibold" : ""}`}
            >
              <label htmlFor={`${field}-input`} className={field === "total" ? "uppercase" : ""}>
                {FIELD_LABELS[field]}
              </label>
              <span className="review-price">
                Rp
                <AmountInput
                  id={`${field}-input`}
                  aria-describedby={describedBy(field, notes.amounts[field])}
                  placeholder="none"
                  value={draft.amounts[field]}
                  isLit={notes.amounts[field].length > 0}
                  onChange={(text) => onChange({ ...draft, amounts: { ...draft.amounts, [field]: text } })}
                />
              </span>
            </Line>
          </li>
        ))}
      </ul>
    </form>
  );
}

const noteId = (id: string) => `${id}-note`;
const describedBy = (id: string, notes: string[], list: string[] = []) =>
  [notes.length ? noteId(id) : "", list.length ? noteId("items") : ""].join(" ").trim() || undefined;

type LineProps = { notes: string[]; phase: number; id: string; className: string; children: ReactNode };

/** One line of the paper. It is lit while it has notes, and they say why. */
function Line({ notes, phase, id, className, children }: LineProps) {
  // Two strengths, one for each number of reasons: the API sends the review no confidence to burn by.
  const doubt = notes.length > 1 ? 0.75 : 0.5;
  return (
    <span
      className={`review-line lit ${className}`}
      data-printed={notes.length > 0}
      style={{ "--doubt": doubt, "--phase": phase } as CSSProperties}
    >
      {children}
      <span className="review-note" id={noteId(id)}>
        {notes.join(", ")}
      </span>
    </span>
  );
}

type AmountInputProps = {
  id?: string;
  label?: string;
  "aria-describedby": string | undefined;
  placeholder: string;
  value: string;
  isLit: boolean;
  onChange: (text: string) => void;
};

/** Typed freely, and set the way the paper prints it when the visitor leaves it. */
function AmountInput({ label, value, isLit, onChange, ...input }: AmountInputProps) {
  const amount = readAmount(value);
  return (
    <input
      {...input}
      className="review-input text-right"
      aria-label={label}
      aria-invalid={amount === "unreadable"}
      data-lit={isLit}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      onBlur={() => {
        if (amount !== "unreadable" && showAmount(amount) !== value) onChange(showAmount(amount));
      }}
    />
  );
}
