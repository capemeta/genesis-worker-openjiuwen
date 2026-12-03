import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type FocusEvent,
  type MouseEvent,
  type ReactNode,
  type RefObject,
} from 'react';
import { createPortal } from 'react-dom';
import './GenesisDockHoverCard.css';

const VIEWPORT_MARGIN = 12;
const CARD_GAP = 12;
const SHOW_DELAY_MS = 100;
const HIDE_DELAY_MS = 100;

interface HoverCardPosition {
  left: number;
  top: number;
  arrowTop: number;
  visible: boolean;
}

export interface UseGenesisDockHoverCardOptions {
  /** Disables hover card (e.g. while a click popover is already open). */
  disabled?: boolean;
  /** External trigger ref when the caller also measures the same button. */
  triggerRef?: RefObject<HTMLButtonElement>;
}

export interface GenesisDockHoverCardTriggerProps {
  onMouseEnter: (event: MouseEvent<HTMLButtonElement>) => void;
  onMouseLeave: () => void;
  onFocus: (event: FocusEvent<HTMLButtonElement>) => void;
  onBlur: () => void;
  onPointerDown: () => void;
}

export function useGenesisDockHoverCard(options?: UseGenesisDockHoverCardOptions) {
  const disabled = options?.disabled ?? false;
  const internalRef = useRef<HTMLButtonElement>(null);
  const triggerRef = options?.triggerRef ?? internalRef;
  const [open, setOpen] = useState(false);
  const showTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const hideTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearTimers = useCallback(() => {
    if (showTimerRef.current !== null) {
      clearTimeout(showTimerRef.current);
      showTimerRef.current = null;
    }
    if (hideTimerRef.current !== null) {
      clearTimeout(hideTimerRef.current);
      hideTimerRef.current = null;
    }
  }, []);

  const hideNow = useCallback(() => {
    clearTimers();
    setOpen(false);
  }, [clearTimers]);

  const scheduleShow = useCallback(() => {
    if (disabled) return;
    clearTimers();
    showTimerRef.current = setTimeout(() => {
      showTimerRef.current = null;
      setOpen(true);
    }, SHOW_DELAY_MS);
  }, [disabled, clearTimers]);

  const scheduleHide = useCallback(() => {
    clearTimers();
    hideTimerRef.current = setTimeout(() => {
      hideTimerRef.current = null;
      setOpen(false);
    }, HIDE_DELAY_MS);
  }, [clearTimers]);

  useEffect(() => clearTimers, [clearTimers]);

  useEffect(() => {
    if (disabled) {
      hideNow();
    }
  }, [disabled, hideNow]);

  useEffect(() => {
    if (!open) return undefined;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        hideNow();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    window.addEventListener('resize', hideNow);
    window.addEventListener('scroll', hideNow, true);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('resize', hideNow);
      window.removeEventListener('scroll', hideNow, true);
    };
  }, [open, hideNow]);

  const triggerProps: GenesisDockHoverCardTriggerProps = {
    onMouseEnter: () => {
      scheduleShow();
    },
    onMouseLeave: () => {
      scheduleHide();
    },
    onFocus: (event) => {
      if (disabled) return;
      if (event.currentTarget.matches(':focus-visible')) {
        clearTimers();
        setOpen(true);
      }
    },
    onBlur: () => {
      hideNow();
    },
    onPointerDown: () => {
      hideNow();
    },
  };

  return {
    open: !disabled && open,
    triggerRef,
    triggerProps,
    hideNow,
  };
}

export interface GenesisDockHoverCardProps {
  open: boolean;
  triggerRef: RefObject<HTMLElement>;
  id?: string;
  testId?: string;
  className?: string;
  children: ReactNode;
}

export function GenesisDockHoverCard({
  open,
  triggerRef,
  id,
  testId,
  className,
  children,
}: GenesisDockHoverCardProps) {
  const cardRef = useRef<HTMLDivElement | null>(null);
  const [pos, setPos] = useState<HoverCardPosition | null>(null);

  useLayoutEffect(() => {
    if (!open) {
      setPos(null);
      return;
    }
    const trigger = triggerRef.current;
    const card = cardRef.current;
    if (!trigger || !card) return;

    const triggerRect = trigger.getBoundingClientRect();
    const cardWidth = card.offsetWidth;
    const cardHeight = card.offsetHeight;
    const triggerCenterY = triggerRect.top + triggerRect.height / 2;

    const maxLeft = Math.max(VIEWPORT_MARGIN, window.innerWidth - cardWidth - VIEWPORT_MARGIN);
    const left = Math.min(Math.round(triggerRect.right + CARD_GAP), maxLeft);

    // Center vertically against the trigger while keeping the card inside viewport.
    const preferredTop = triggerCenterY - cardHeight / 2;
    const maxTop = Math.max(VIEWPORT_MARGIN, window.innerHeight - cardHeight - VIEWPORT_MARGIN);
    const top = Math.round(Math.max(VIEWPORT_MARGIN, Math.min(preferredTop, maxTop)));

    const rawArrowTop = Math.round(triggerCenterY - top);
    const arrowTop = Math.max(14, Math.min(rawArrowTop, Math.max(14, cardHeight - 14)));

    setPos({
      left,
      top,
      arrowTop,
      visible: true,
    });
  }, [open, triggerRef, children]);

  if (!open || typeof document === 'undefined') {
    return null;
  }

  return createPortal(
    <div
      ref={cardRef}
      id={id}
      role="tooltip"
      data-testid={testId}
      className={`genesis-dock-hover-card${pos?.visible ? ' is-visible' : ''}${className ? ` ${className}` : ''}`}
      style={{
        left: pos ? `${pos.left}px` : '-9999px',
        top: pos ? `${pos.top}px` : '-9999px',
      }}
    >
      <span
        className="genesis-dock-hover-card__arrow"
        style={{ top: pos ? `${pos.arrowTop}px` : '50%' }}
        aria-hidden
      />
      <div className="genesis-dock-hover-card__body">{children}</div>
    </div>,
    document.body,
  );
}
