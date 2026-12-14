import { useId, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { categoryLabels, type Category } from "../types/combos";
import styles from "../styles.module.css";

const categories = Object.keys(categoryLabels) as Category[];

interface Drag {
  from: number;
  to: number;
  pointer: number;
  startY: number;
  offset: number;
  rowHeight: number;
}

export function CategoryEditor({ value, onChange }: {
  value: Category[];
  onChange: (categories: Category[]) => void;
}) {
  const list = useRef<HTMLOListElement>(null);
  const hint = useId();
  const [drag, setDrag] = useState<Drag | null>(null);
  const [announcement, announce] = useState("");
  const available = categories.filter((category) => !value.includes(category));

  function move(from: number, to: number) {
    if (from === to || to < 0 || to >= value.length) return;
    const next = [...value];
    const [category] = next.splice(from, 1);
    next.splice(to, 0, category);
    onChange(next);
    announce(`${categoryLabels[category]} moved to position ${to + 1} of ${next.length}.`);
  }

  function begin(event: PointerEvent<HTMLButtonElement>, index: number) {
    if (!event.isPrimary || event.button !== 0 || value.length < 2 || !list.current) return;
    const rowHeight = list.current.children[index].getBoundingClientRect().height;
    if (!rowHeight) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    setDrag({ from: index, to: index, startY: event.clientY, pointer: event.pointerId, offset: 0, rowHeight });
  }

  function position(event: PointerEvent<HTMLButtonElement>, active: Drag) {
    const min = -active.from * active.rowHeight;
    const max = (value.length - 1 - active.from) * active.rowHeight;
    const offset = Math.max(min, Math.min(max, event.clientY - active.startY));
    return { ...active, offset, to: active.from + Math.round(offset / active.rowHeight) };
  }

  function finish(event: PointerEvent<HTMLButtonElement>) {
    if (!drag || event.pointerId !== drag.pointer) return;
    const { from, to } = position(event, drag);
    setDrag(null);
    move(from, to);
  }

  function keyboard(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    if (event.key === "Escape") {
      setDrag(null);
      return;
    }
    if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
    event.preventDefault();
    const handle = event.currentTarget;
    move(index, index + (event.key === "ArrowUp" ? -1 : 1));
    requestAnimationFrame(() => handle.focus({ preventScroll: true }));
  }

  function displacement(index: number) {
    if (!drag) return 0;
    if (index === drag.from) return drag.offset;
    if (index > drag.from && index <= drag.to) return -drag.rowHeight;
    if (index < drag.from && index >= drag.to) return drag.rowHeight;
    return 0;
  }

  return (
    <fieldset className={styles.field}>
      <legend>Meal categories</legend>
      <span className={styles.categoryHint}>Drag to reorder</span>
      <span className={styles.srOnly} id={hint}>Drag the handle or use the up and down arrow keys to change position.</span>
      <ol className={styles.categoryList} ref={list}>
        {value.map((category, index) => (
          <li key={category} className={styles.category}>
            <div className={styles.categoryRow} data-dragging={index === drag?.from || undefined}
              style={drag ? { transform: `translateY(${displacement(index)}px)` } : undefined}>
              <button type="button" className={styles.handle} disabled={value.length < 2}
                aria-label={`Reorder ${categoryLabels[category]}, position ${index + 1} of ${value.length}`}
                aria-describedby={hint} onKeyDown={(event) => keyboard(event, index)}
                onPointerDown={(event) => begin(event, index)}
                onPointerMove={(event) => {
                  if (drag && event.pointerId === drag.pointer) setDrag(position(event, drag));
                }}
                onPointerUp={finish} onPointerCancel={() => setDrag(null)} onLostPointerCapture={() => setDrag(null)}>
                <span className={styles.grip} aria-hidden="true" />
                {categoryLabels[category]}
              </button>
              <button type="button" className={styles.removeCategory} aria-label={`Remove ${categoryLabels[category]}`}
                disabled={value.length === 1} onClick={() => onChange(value.filter((item) => item !== category))}>×</button>
            </div>
          </li>
        ))}
      </ol>
      {available.length > 0 && (
        <label className={styles.addCategory}>
          <span aria-hidden="true">＋</span> Add category
          <select aria-label="Category to add" value="" onChange={(event) => {
            const selected = event.target.value as Category;
            if (available.includes(selected)) onChange([...value, selected]);
          }}>
            <option value="" disabled>Add category</option>
            {available.map((category) => <option key={category} value={category}>{categoryLabels[category]}</option>)}
          </select>
        </label>
      )}
      <span className={styles.srOnly} role="status">{announcement}</span>
    </fieldset>
  );
}
