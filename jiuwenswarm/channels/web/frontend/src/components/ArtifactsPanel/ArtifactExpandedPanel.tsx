import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  Copy,
  Download,
  ExternalLink,
  FileText,
  FolderOpen,
  Maximize2,
  Minimize2,
  MoreHorizontal,
  RefreshCw,
  Send,
  Sparkles,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useSessionArtifacts, ArtifactList } from '.';
import { FileIcon } from '../FileIcon';
import { FilePreview } from './FilePreview';
import { resolvePreviewableArtifact } from './artifactPreviewRegistry';
import { artifactTextPreviewUrl, decodeTextBytes, previewKind } from './filePreviewModel';
import { gatewayFetch } from '../../services/gatewayFetch';
import { writeClipboard } from '../../utils/writeClipboard';
import { toast } from '../ui/Toast/toastStore';
import {
  canUseLocalFileActions,
  downloadArtifactFile,
  openArtifactLocally,
  revealArtifactInFolder,
} from '../../genesis/office/localFileActions';
import {
  buildArtifactRefinePrompt,
  getArtifactRefinePresets,
} from '../../genesis/office/artifactRefinePresets';
import { fillOfficeComposerDraft, sendOfficePrompt } from '../../genesis/office/officeChatBridge';
import BackIcon from '../../assets/work-mode/back.svg?react';
import ArrowLeftIcon from '../../assets/work-mode/arrow-left.svg?react';
import ArrowRightIcon from '../../assets/work-mode/arrow-right.svg?react';
import '../../genesis/office/ArtifactWorkspace.css';

const COPYABLE_TEXT_KINDS = new Set(['markdown', 'text', 'code', 'json', 'jsonl']);

export function ArtifactExpandedPanel({
  selectedArtifactId,
  onSelectArtifact,
}: {
  selectedArtifactId?: string;
  onSelectArtifact: (artifactId: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const artifacts = useSessionArtifacts();
  // 素材（session assets）不一定在消息产物里：只有走过 send_file_to_user 的才会进
  // buildArtifacts。点素材时先把它登记进 registry，这里查不到列表就回退查 registry，
  // 素材于是也能像产物一样打开预览。prev/next 只在命中列表时可用，避免跳到不相关的产物。
  const listedArtifact = artifacts.find(a => a.id === selectedArtifactId) ?? null;
  const selectedArtifact = listedArtifact ?? resolvePreviewableArtifact(selectedArtifactId);
  const selectedIndex = listedArtifact ? artifacts.findIndex(a => a.id === listedArtifact.id) : -1;
  const hasPrev = selectedIndex > 0;
  const hasNext = Boolean(listedArtifact) && selectedIndex < artifacts.length - 1;
  const [, setInvalidPresentationIds] = useState<Set<string>>(() => new Set());
  const [refineOpen, setRefineOpen] = useState(false);
  const [refineText, setRefineText] = useState('');
  const [moreOpen, setMoreOpen] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);
  const moreMenuRef = useRef<HTMLDivElement>(null);
  const refineInputRef = useRef<HTMLInputElement>(null);

  const handlePresentationStructureInvalidChange = useCallback((artifactId: string, invalid: boolean) => {
    setInvalidPresentationIds(current => {
      if (current.has(artifactId) === invalid) return current;
      const next = new Set(current);
      if (invalid) next.add(artifactId);
      else next.delete(artifactId);
      return next;
    });
  }, []);

  // Reset transient toolbar overlays when switching active artifact.
  useEffect(() => {
    setMoreOpen(false);
    setRefineText('');
    setRefreshTick(0);
  }, [selectedArtifact?.id]);

  // Focus refinement input when opening the quick-refine drawer.
  useEffect(() => {
    if (refineOpen) {
      refineInputRef.current?.focus();
    }
  }, [refineOpen]);

  // Close more menu on outside pointerdown.
  useEffect(() => {
    if (!moreOpen) return;
    const handlePointerDown = (event: PointerEvent) => {
      if (!moreMenuRef.current?.contains(event.target as Node)) {
        setMoreOpen(false);
      }
    };
    document.addEventListener('pointerdown', handlePointerDown);
    return () => document.removeEventListener('pointerdown', handlePointerDown);
  }, [moreOpen]);

  // Escape closes fullscreen modal or dropdown cleanly.
  useEffect(() => {
    if (!fullscreen && !moreOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      if (moreOpen) {
        setMoreOpen(false);
      } else if (fullscreen) {
        setFullscreen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [fullscreen, moreOpen]);

  const localActionsAvailable = useMemo(
    () => canUseLocalFileActions(selectedArtifact),
    [selectedArtifact],
  );

  const refinePresets = useMemo(
    () => (selectedArtifact ? getArtifactRefinePresets(selectedArtifact) : []),
    [selectedArtifact],
  );

  const isTextCopyable = useMemo(() => {
    if (!selectedArtifact) return false;
    return COPYABLE_TEXT_KINDS.has(previewKind(selectedArtifact));
  }, [selectedArtifact]);

  const handleDownload = useCallback(async () => {
    if (!selectedArtifact) return;
    const outcome = await downloadArtifactFile(selectedArtifact);
    if (outcome === 'failed') {
      toast.open({ content: t('artifacts.downloadFailed', { name: selectedArtifact.name }), variant: 'error' });
    }
  }, [selectedArtifact, t]);

  const handleOpenLocal = useCallback(async () => {
    if (!selectedArtifact) return;
    const result = await openArtifactLocally(selectedArtifact);
    if (result.ok) {
      toast.open({ content: t('artifacts.office.openedLocally', { name: selectedArtifact.name }), variant: 'success' });
    } else if (result.error === 'executable_blocked') {
      toast.open({ content: t('artifacts.office.openBlockedExecutable'), variant: 'warning' });
    } else {
      toast.open({ content: t('artifacts.office.openLocalFailed'), variant: 'error' });
    }
  }, [selectedArtifact, t]);

  const handleRevealInFolder = useCallback(async () => {
    if (!selectedArtifact) return;
    const result = await revealArtifactInFolder(selectedArtifact);
    if (!result.ok) {
      toast.open({ content: t('artifacts.office.revealFailed'), variant: 'error' });
    }
  }, [selectedArtifact, t]);

  const handleCopyPath = useCallback(async () => {
    if (!selectedArtifact?.path) return;
    setMoreOpen(false);
    const copied = await writeClipboard(selectedArtifact.path);
    if (copied) {
      toast.open({ content: t('artifacts.office.pathCopied'), variant: 'success' });
    }
  }, [selectedArtifact, t]);

  const handleCopyContent = useCallback(async () => {
    if (!selectedArtifact) return;
    setMoreOpen(false);
    const url = artifactTextPreviewUrl(selectedArtifact, window.location.origin);
    if (!url) {
      toast.open({ content: t('artifacts.office.copyContentFailed'), variant: 'error' });
      return;
    }
    try {
      const response = await gatewayFetch(url, { cache: 'no-store' });
      if (!response.ok) throw new Error('fetch_failed');
      const content = decodeTextBytes(await response.arrayBuffer());
      const copied = await writeClipboard(content);
      if (copied) {
        toast.open({ content: t('artifacts.office.contentCopied'), variant: 'success' });
      }
    } catch {
      toast.open({ content: t('artifacts.office.copyContentFailed'), variant: 'error' });
    }
  }, [selectedArtifact, t]);

  const handleRefreshPreview = useCallback(() => {
    setMoreOpen(false);
    setRefreshTick(n => n + 1);
    toast.open({ content: t('artifacts.office.previewRefreshed'), variant: 'info' });
  }, [t]);

  const handleSubmitRefine = useCallback(
    (instructionOverride?: string) => {
      if (!selectedArtifact) return;
      const instruction = (instructionOverride ?? refineText).trim();
      if (!instruction) return;
      const prompt = buildArtifactRefinePrompt(selectedArtifact, instruction, i18n.language);
      sendOfficePrompt({ text: prompt });
      setRefineText('');
      setRefineOpen(false);
      setFullscreen(false);
    },
    [selectedArtifact, refineText, i18n.language],
  );

  const handleInsertRefineDraft = useCallback(() => {
    if (!selectedArtifact) return;
    const instruction = refineText.trim() || t('artifacts.office.refinePlaceholder');
    const prompt = buildArtifactRefinePrompt(selectedArtifact, instruction, i18n.language);
    fillOfficeComposerDraft({ text: prompt, replace: true });
    setRefineOpen(false);
    setFullscreen(false);
  }, [selectedArtifact, refineText, i18n.language, t]);

  const renderPreviewWorkspace = (isModal: boolean) => {
    if (!selectedArtifact) return null;
    const canDownload = Boolean(selectedArtifact.downloadUrl || selectedArtifact.path);
    const previewKey = `${selectedArtifact.id}:${selectedArtifact.downloadUrl ?? selectedArtifact.path ?? ''}:${refreshTick}`;

    return (
      <>
        <div
          className="office-artifact-toolbar shrink-0"
          data-testid={isModal ? 'artifact-fullscreen-toolbar' : 'artifact-preview-toolbar'}
        >
          <div className="office-artifact-toolbar__left">
            {!isModal ? (
              <button
                type="button"
                className="office-artifact-icon-btn shrink-0"
                data-testid="artifact-back"
                title={t('artifacts.office.backToList')}
                aria-label={t('artifacts.office.backToList')}
                onClick={() => onSelectArtifact('')}
              >
                <BackIcon width={15} height={15} />
              </button>
            ) : null}
            {!isModal ? <div className="office-artifact-toolbar__divider" /> : null}
            <div className="office-artifact-toolbar__title" data-testid={isModal ? undefined : 'artifact-preview-name'}>
              <FileIcon fileName={selectedArtifact.name} size={16} className="shrink-0" />
              <span className="office-artifact-toolbar__name" title={selectedArtifact.path || selectedArtifact.name}>
                {selectedArtifact.name}
              </span>
            </div>
          </div>

          <div className="office-artifact-toolbar__actions">
            <button
              type="button"
              className={`office-artifact-refine-btn${refineOpen ? ' is-active' : ''}`}
              data-testid={isModal ? 'artifact-fullscreen-refine' : 'artifact-refine-toggle'}
              title={t('artifacts.office.refineTooltip')}
              onClick={() => setRefineOpen(open => !open)}
            >
              <Sparkles size={13} />
              <span>{t('artifacts.office.refine')}</span>
            </button>

            {localActionsAvailable && (
              <>
                <button
                  type="button"
                  className="office-artifact-icon-btn"
                  data-testid={isModal ? 'artifact-fullscreen-open-local' : 'artifact-open-local'}
                  title={t('artifacts.office.openLocally')}
                  aria-label={t('artifacts.office.openLocally')}
                  onClick={() => void handleOpenLocal()}
                >
                  <ExternalLink size={15} />
                </button>
                <button
                  type="button"
                  className="office-artifact-icon-btn"
                  data-testid={isModal ? 'artifact-fullscreen-reveal' : 'artifact-reveal-folder'}
                  title={t('artifacts.office.openFolder')}
                  aria-label={t('artifacts.office.openFolder')}
                  onClick={() => void handleRevealInFolder()}
                >
                  <FolderOpen size={15} />
                </button>
              </>
            )}

            <button
              type="button"
              className="office-artifact-icon-btn"
              data-testid={isModal ? 'artifact-fullscreen-download' : 'artifact-download'}
              title={t('artifacts.download')}
              aria-label={t('artifacts.download')}
              disabled={!canDownload}
              onClick={() => void handleDownload()}
            >
              <Download size={15} />
            </button>

            <button
              type="button"
              className="office-artifact-icon-btn"
              data-testid={isModal ? 'artifact-exit-fullscreen' : 'artifact-enter-fullscreen'}
              title={isModal ? t('artifacts.office.exitFullscreen') : t('artifacts.office.fullscreen')}
              aria-label={isModal ? t('artifacts.office.exitFullscreen') : t('artifacts.office.fullscreen')}
              onClick={() => setFullscreen(v => !v)}
            >
              {isModal ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
            </button>

            <div className="office-artifact-more-wrap" ref={isModal ? undefined : moreMenuRef}>
              <button
                type="button"
                className="office-artifact-icon-btn"
                data-testid={isModal ? 'artifact-fullscreen-more' : 'artifact-more-actions'}
                title={t('artifacts.office.moreActions')}
                aria-label={t('artifacts.office.moreActions')}
                aria-expanded={moreOpen}
                onClick={() => setMoreOpen(open => !open)}
              >
                <MoreHorizontal size={15} />
              </button>
              {moreOpen && (
                <div className="office-artifact-more-menu" role="menu" data-testid="artifact-more-menu">
                  <button
                    type="button"
                    role="menuitem"
                    className="office-artifact-more-item"
                    onClick={handleRefreshPreview}
                  >
                    <RefreshCw size={14} />
                    <span>{t('artifacts.office.refreshPreview')}</span>
                  </button>
                  {selectedArtifact.path && (
                    <button
                      type="button"
                      role="menuitem"
                      className="office-artifact-more-item"
                      onClick={() => void handleCopyPath()}
                    >
                      <Copy size={14} />
                      <span>{t('artifacts.office.copyPath')}</span>
                    </button>
                  )}
                  {isTextCopyable && (
                    <button
                      type="button"
                      role="menuitem"
                      className="office-artifact-more-item"
                      onClick={() => void handleCopyContent()}
                    >
                      <FileText size={14} />
                      <span>{t('artifacts.office.copyContent')}</span>
                    </button>
                  )}
                  {(hasPrev || hasNext) && <div className="office-artifact-more-sep" />}
                  {hasPrev && (
                    <button
                      type="button"
                      role="menuitem"
                      className="office-artifact-more-item"
                      onClick={() => {
                        setMoreOpen(false);
                        onSelectArtifact(artifacts[selectedIndex - 1].id);
                      }}
                    >
                      <ArrowLeftIcon width={14} height={14} />
                      <span>{t('artifacts.office.prevArtifact')}</span>
                    </button>
                  )}
                  {hasNext && (
                    <button
                      type="button"
                      role="menuitem"
                      className="office-artifact-more-item"
                      onClick={() => {
                        setMoreOpen(false);
                        onSelectArtifact(artifacts[selectedIndex + 1].id);
                      }}
                    >
                      <ArrowRightIcon width={14} height={14} />
                      <span>{t('artifacts.office.nextArtifact')}</span>
                    </button>
                  )}
                </div>
              )}
            </div>

            {!isModal && (
              <>
                <div className="office-artifact-toolbar__divider" />
                <button
                  type="button"
                  className="office-artifact-icon-btn shrink-0"
                  data-testid="artifact-prev"
                  title={t('artifacts.office.prevArtifact')}
                  aria-label={t('artifacts.office.prevArtifact')}
                  disabled={!hasPrev}
                  onClick={() => hasPrev && onSelectArtifact(artifacts[selectedIndex - 1].id)}
                >
                  <ArrowLeftIcon width={15} height={15} />
                </button>
                <button
                  type="button"
                  className="office-artifact-icon-btn shrink-0"
                  data-testid="artifact-next"
                  title={t('artifacts.office.nextArtifact')}
                  aria-label={t('artifacts.office.nextArtifact')}
                  disabled={!hasNext}
                  onClick={() => hasNext && onSelectArtifact(artifacts[selectedIndex + 1].id)}
                >
                  <ArrowRightIcon width={15} height={15} />
                </button>
              </>
            )}
          </div>
        </div>

        {refineOpen && (
          <div className="office-refine-drawer shrink-0" data-testid="artifact-refine-drawer">
            <div className="office-refine-drawer__presets">
              {refinePresets.map(preset => (
                <button
                  key={preset.id}
                  type="button"
                  className="office-refine-chip"
                  data-testid={`artifact-refine-chip-${preset.id}`}
                  onClick={() => {
                    const text = t(preset.instructionKey);
                    setRefineText(text);
                    refineInputRef.current?.focus();
                  }}
                >
                  {t(preset.labelKey)}
                </button>
              ))}
            </div>
            <form
              className="office-refine-drawer__form"
              onSubmit={event => {
                event.preventDefault();
                handleSubmitRefine();
              }}
            >
              <input
                ref={isModal ? undefined : refineInputRef}
                type="text"
                className="office-refine-input"
                data-testid="artifact-refine-input"
                value={refineText}
                onChange={event => setRefineText(event.target.value)}
                placeholder={t('artifacts.office.refinePlaceholder')}
              />
              <button
                type="button"
                className="office-refine-draft-btn"
                data-testid="artifact-refine-fill-draft"
                disabled={!refineText.trim()}
                title={t('artifacts.office.insertToComposer')}
                onClick={handleInsertRefineDraft}
              >
                {t('artifacts.office.insertToComposerShort')}
              </button>
              <button
                type="submit"
                className="office-refine-send-btn"
                data-testid="artifact-refine-send"
                disabled={!refineText.trim()}
              >
                <Send size={12} />
                <span>{t('artifacts.office.sendRefine')}</span>
              </button>
            </form>
          </div>
        )}

        <div
          className={isModal ? 'office-artifact-fullscreen-body' : 'min-h-0 flex-1 overflow-hidden bg-transparent p-3'}
          data-testid={isModal ? 'artifact-fullscreen-surface' : 'artifact-preview-surface'}
        >
          <FilePreview
            key={previewKey}
            artifact={selectedArtifact}
            onPresentationStructureInvalidChange={handlePresentationStructureInvalidChange}
          />
        </div>
      </>
    );
  };

  if (selectedArtifact) {
    return (
      <>
        <div data-variant="artifacts-preview" className="flex min-w-0 flex-1 flex-col overflow-hidden">
          {renderPreviewWorkspace(false)}
        </div>
        {fullscreen &&
          createPortal(
            <div
              className="office-artifact-fullscreen-backdrop"
              role="dialog"
              aria-modal="true"
              aria-label={selectedArtifact.name}
              data-testid="artifact-fullscreen-modal"
              onClick={event => {
                if (event.target === event.currentTarget) setFullscreen(false);
              }}
            >
              <div className="office-artifact-fullscreen-shell">{renderPreviewWorkspace(true)}</div>
            </div>,
            document.body,
          )}
      </>
    );
  }

  return (
    <div data-variant="artifacts" className="flex min-w-0 flex-1 flex-col overflow-hidden px-6 pb-6">
      <div className="flex h-8 items-center justify-between gap-3 my-6">
        <h2 className="text-sm font-semibold leading-5 text-text-strong" data-testid="tool-panel-artifacts-title">
          {t('artifacts.title')}
        </h2>
      </div>
      {/* 负 margin 让滚动容器延伸到面板右缘，滚动条贴到最右侧；pr-6 保持列表内容与滚动条之间原有的右侧间距 */}
      <ArtifactList selectedArtifactId={selectedArtifactId} onSelectArtifact={onSelectArtifact} className="-mr-6 flex-1 pr-6" />
    </div>
  );
}
