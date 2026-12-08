'use client';

import { useEffect, useId, useRef, useState } from 'react';
import { Check, Palette } from 'lucide-react';
import { useTheme } from '@/components/ThemeProvider';
import { THEME_IDS, THEME_LABELS, type ThemeId } from '@/lib/theme';

export default function ThemeToggle() {
  const { theme, setTheme } = useTheme();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const menuId = useId();

  useEffect(() => {
    if (!open) return;

    function handlePointer(event: MouseEvent) {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    }

    function handleKey(event: KeyboardEvent) {
      if (event.key === 'Escape') setOpen(false);
    }

    document.addEventListener('mousedown', handlePointer);
    document.addEventListener('keydown', handleKey);
    return () => {
      document.removeEventListener('mousedown', handlePointer);
      document.removeEventListener('keydown', handleKey);
    };
  }, [open]);

  function choose(next: ThemeId) {
    setTheme(next);
    setOpen(false);
  }

  return (
    <div className="theme-toggle" ref={rootRef}>
      <button
        className="icon-button"
        type="button"
        aria-label="Choose color theme"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => setOpen((current) => !current)}
      >
        <Palette size={17} />
      </button>
      {open && (
        <div className="theme-menu" id={menuId} role="menu" aria-label="Color themes">
          {THEME_IDS.map((id) => {
            const selected = id === theme;
            return (
              <button
                key={id}
                type="button"
                role="menuitemradio"
                aria-checked={selected}
                className={`theme-menu-item${selected ? ' theme-menu-item-active' : ''}`}
                onClick={() => choose(id)}
              >
                <span className={`theme-swatch theme-swatch-${id}`} aria-hidden="true" />
                <span>{THEME_LABELS[id]}</span>
                {selected ? <Check size={14} className="theme-menu-check" /> : <span className="theme-menu-spacer" />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
