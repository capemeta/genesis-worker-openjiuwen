import { useEffect, useState } from 'react';
import { Check, Info, Send, Users, X } from 'lucide-react';
import { tLib } from './i18n';
import {
  dispatchFilesToColleague,
  fetchLibraryColleagues,
  type ColleagueSummary,
  type LibraryItem,
} from './libraryApi';
import { dispatchLibraryToColleague } from './libraryChatBridge';

interface ColleagueDispatchModalProps {
  open: boolean;
  lang: string;
  items?: LibraryItem[];
  folderPath?: string;
  initialInstruction?: string;
  onClose: () => void;
  onDispatched?: (colleagueName: string) => void;
}

export function ColleagueDispatchModal({
  open,
  lang,
  items,
  folderPath,
  initialInstruction = '',
  onClose,
  onDispatched,
}: ColleagueDispatchModalProps) {
  const [colleagues, setColleagues] = useState<ColleagueSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const [instruction, setInstruction] = useState(initialInstruction);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setInstruction(initialInstruction);
    setError(null);
    setLoading(true);
    void fetchLibraryColleagues()
      .then((res) => {
        const active = res.colleagues.filter((c) => c.enabled);
        const list = active.length > 0 ? active : res.colleagues;
        setColleagues(list);
        if (list.length > 0) setSelectedId(list[0].id);
      })
      .catch(() => setColleagues([]))
      .finally(() => setLoading(false));
  }, [open, initialInstruction]);

  if (!open) return null;

  const handleConfirm = async () => {
    if (!selectedId || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await dispatchFilesToColleague({
        colleagueId: selectedId,
        items: items?.filter((i) => !i.is_dir).map((i) => ({ source: i.source, path: i.path })),
        folderPath,
        instruction,
      });
      onDispatched?.(res.colleague_name);
      onClose();
      dispatchLibraryToColleague({
        colleagueId: res.colleague_id,
        promptText: res.prompt_text,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Dispatch failed');
    } finally {
      setSubmitting(false);
    }
  };

  const targetSummary = folderPath
    ? `📁 ${folderPath}`
    : items && items.length === 1
      ? items[0].name
      : `${items?.length || 0} ${tLib('navTitle', lang)}`;

  return (
    <div className="gl-modal-backdrop" onClick={onClose}>
      <div className="gl-modal gl-dispatch-modal" onClick={(e) => e.stopPropagation()}>
        <header className="gl-modal-header">
          <div className="gl-modal-title-with-icon">
            <span className="gl-badge gl-badge--sm gl-badge--doc">
              <Send size={14} />
            </span>
            <h3 className="gl-modal-title">{tLib('dispatchModalTitle', lang)}</h3>
          </div>
          <button type="button" className="gl-icon-btn" onClick={onClose}>
            <X size={16} />
          </button>
        </header>

        <div className="gl-dispatch-body">
          <div className="gl-dispatch-summary">
            <span>{targetSummary}</span>
          </div>

          <div className="gl-dispatch-section-label">{tLib('dispatchPickEmployee', lang)}</div>
          {loading ? (
            <div className="gl-dispatch-empty">...</div>
          ) : colleagues.length === 0 ? (
            <div className="gl-dispatch-empty">
              <Users size={18} />
              <span>{tLib('noActiveColleagues', lang)}</span>
            </div>
          ) : (
            <div className="gl-colleague-pick-list">
              {colleagues.map((col) => {
                const isSelected = selectedId === col.id;
                return (
                  <button
                    key={col.id}
                    type="button"
                    className={`gl-colleague-pick-card${isSelected ? ' is-selected' : ''}`}
                    onClick={() => setSelectedId(col.id)}
                  >
                    <span
                      className="gl-colleague-avatar gl-colleague-avatar--md"
                      style={{
                        background: `linear-gradient(135deg, hsl(${col.avatar_hue} 78% 54%), hsl(${(col.avatar_hue + 32) % 360} 78% 46%))`,
                      }}
                    >
                      {(col.name || '?').slice(0, 1)}
                    </span>
                    <div className="gl-colleague-pick-meta">
                      <div className="gl-colleague-pick-name">{col.name}</div>
                      {col.description && (
                        <div className="gl-colleague-pick-desc">{col.description}</div>
                      )}
                    </div>
                    {isSelected && (
                      <span className="gl-colleague-pick-check">
                        <Check size={14} />
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          )}

          <div className="gl-dispatch-section-label">{tLib('dispatchInstructionLabel', lang)}</div>
          <textarea
            className="gl-dispatch-textarea"
            rows={2}
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            placeholder={tLib('dispatchInstructionPlaceholder', lang)}
          />

          <div className="gl-dispatch-hint">
            <Info size={13} />
            <span>{tLib('dispatchNote', lang)}</span>
          </div>

          {error && <div className="gl-modal-error">{error}</div>}
        </div>

        <footer className="gl-modal-footer">
          <button type="button" className="gl-secondary-btn" onClick={onClose}>
            {tLib('cancel', lang)}
          </button>
          <button
            type="button"
            className="gl-primary-btn"
            disabled={!selectedId || submitting || colleagues.length === 0}
            onClick={() => void handleConfirm()}
          >
            <Send size={14} />
            <span>{tLib('dispatchConfirm', lang)}</span>
          </button>
        </footer>
      </div>
    </div>
  );
}
