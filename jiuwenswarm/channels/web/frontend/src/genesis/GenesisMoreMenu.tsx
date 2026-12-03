import { useEffect, useRef, useState, type ReactNode } from 'react';
import { MoreHorizontal } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import './GenesisMoreMenu.css';

export interface GenesisMoreMenuItem {
  key: string;
  label: string;
  description: string;
  icon: ReactNode;
  active: boolean;
  onSelect: () => void;
}

export interface GenesisMoreMenuProps {
  items: readonly GenesisMoreMenuItem[];
}

export function GenesisMoreMenu({ items }: GenesisMoreMenuProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return undefined;
    const handlePointerDown = (event: PointerEvent) => {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false);
    };
    window.addEventListener('pointerdown', handlePointerDown);
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('pointerdown', handlePointerDown);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [open]);

  if (items.length === 0) return null;

  const hasActive = items.some((item) => item.active);

  return (
    <div className="genesis-more-menu" ref={rootRef} data-testid="genesis-more-menu">
      <button
        type="button"
        className={`icon-rail-nav-item${hasActive || open ? ' icon-rail-nav-item--active' : ''}`}
        aria-haspopup="menu"
        aria-expanded={open}
        title={t('genesis.more.tooltip')}
        onClick={() => setOpen((prev) => !prev)}
        data-testid="session-sidebar-more-button"
      >
        <span className="icon-rail-nav-item__icon">
          <MoreHorizontal size={18} strokeWidth={1.8} aria-hidden />
        </span>
        <span className="icon-rail-nav-item__label">{t('genesis.nav.more')}</span>
      </button>

      {open && (
        <div className="genesis-more-menu__popover" role="menu" aria-label={t('genesis.more.title')}>
          <div className="genesis-more-menu__header">{t('genesis.more.title')}</div>
          <div className="genesis-more-menu__list">
            {items.map((item) => (
              <button
                key={item.key}
                type="button"
                role="menuitem"
                className={`genesis-more-menu__item${item.active ? ' is-active' : ''}`}
                data-testid="session-sidebar-nav-item"
                data-variant={item.key}
                onClick={() => {
                  setOpen(false);
                  item.onSelect();
                }}
              >
                <span className="genesis-more-menu__item-icon" aria-hidden>
                  {item.icon}
                </span>
                <span className="genesis-more-menu__item-copy">
                  <span className="genesis-more-menu__item-title">{item.label}</span>
                  <span className="genesis-more-menu__item-desc">{item.description}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
