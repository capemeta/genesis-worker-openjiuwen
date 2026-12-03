import { useEffect, useState } from 'react';
import { Loader2, X } from 'lucide-react';
import { forkGenesisSkillToLocal, GenesisSkillsApiError } from './genesisSkillsApi';
import './GenesisOrgSkillsSection.css';

const TARGET_NAME_RE = /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/;

interface GenesisSkillForkModalProps {
  open: boolean;
  sourceName: string;
  onClose: () => void;
  onForked: (targetName: string) => void;
}

export function GenesisSkillForkModal({
  open,
  sourceName,
  onClose,
  onForked,
}: GenesisSkillForkModalProps) {
  const [targetName, setTargetName] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errorText, setErrorText] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setTargetName(`${sourceName}-local`.slice(0, 64));
    setErrorText(null);
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submitting) {
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, sourceName, submitting, onClose]);

  if (!open) return null;

  const trimmed = targetName.trim();
  const validName = trimmed.length > 0 && trimmed.length <= 64 && TARGET_NAME_RE.test(trimmed) && trimmed !== sourceName;

  const handleSubmit = async () => {
    if (!validName || submitting) return;
    setSubmitting(true);
    setErrorText(null);
    try {
      const res = await forkGenesisSkillToLocal(sourceName, trimmed);
      onForked(res.target_name);
      onClose();
    } catch (err) {
      if (err instanceof GenesisSkillsApiError) {
        setErrorText(err.info.message);
      } else {
        setErrorText('另存为个人技能失败，请稍后重试');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="genesis-org-skills__modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="另存为个人技能"
      onClick={() => {
        if (!submitting) onClose();
      }}
    >
      <div className="genesis-org-skills__modal" style={{ maxWidth: 460 }} onClick={(e) => e.stopPropagation()}>
        <div className="genesis-org-skills__modal-header">
          <span className="genesis-org-skills__card-title">另存为个人技能</span>
          <button
            type="button"
            className="genesis-org-skills__link-btn"
            aria-label="关闭"
            disabled={submitting}
            onClick={onClose}
          >
            <X size={16} aria-hidden="true" />
          </button>
        </div>
        <div className="genesis-org-skills__modal-body">
          <p className="text-xs text-text-muted mb-3">
            组织技能「{sourceName}」为只读托管状态。另存为个人技能后，将生成完全脱离组织控制的独立副本，可在本地自由编辑且断网可用。
          </p>
          <label className="block text-xs font-medium text-text-strong mb-1.5" htmlFor="genesis-fork-target-name">
            新技能标识（小写字母开头，仅含小写字母、数字和连字符）
          </label>
          <input
            id="genesis-fork-target-name"
            type="text"
            value={targetName}
            autoFocus
            disabled={submitting}
            onChange={(e) => {
              setTargetName(e.target.value);
              setErrorText(null);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && validName) {
                void handleSubmit();
              }
            }}
            className="w-full h-9 px-3 rounded-lg border border-border bg-card text-sm text-text outline-none focus:border-accent"
            placeholder="例如：my-bid-review"
          />
          {errorText ? (
            <p className="mt-2 text-xs text-red-600" role="alert">
              {errorText}
            </p>
          ) : null}
        </div>
        <div className="genesis-org-skills__modal-footer">
          <button
            type="button"
            className="genesis-org-skills__link-btn"
            disabled={submitting}
            onClick={onClose}
          >
            取消
          </button>
          <button
            type="button"
            className="genesis-org-skills__primary-btn inline-flex items-center gap-1.5 disabled:opacity-50"
            disabled={!validName || submitting}
            onClick={() => void handleSubmit()}
          >
            {submitting ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : null}
            确认另存
          </button>
        </div>
      </div>
    </div>
  );
}
