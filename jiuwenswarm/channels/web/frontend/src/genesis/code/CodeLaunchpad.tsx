import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ArrowUpRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { fillOfficeComposerDraft } from '../office/officeChatBridge';
import {
  CODE_LAUNCHPAD_TABS,
  findFirstTemplateSlot,
  getCodeLaunchpadDefaultTab,
  getCodeLaunchpadTab,
  type CodeCardItem,
  type CodeTabId,
} from './codeScenes';
import { CodeMiniPreview } from './CodeMiniPreviews';
import './CodeLaunchpad.css';

export interface CodeLaunchpadProps {
  /** Non-null when the user has selected a specific local project directory. */
  boundProjectName: string | null;
  selectedCardId: string | null;
  onSelectCard: (cardId: string | null) => void;
}

export function CodeLaunchpad({
  boundProjectName,
  selectedCardId,
  onSelectCard,
}: CodeLaunchpadProps) {
  const { t } = useTranslation();
  const [activeTabId, setActiveTabId] = useState<CodeTabId>(() =>
    getCodeLaunchpadDefaultTab(Boolean(boundProjectName)),
  );
  const previousProjectRef = useRef<string | null>(boundProjectName);

  useEffect(() => {
    const prev = previousProjectRef.current;
    previousProjectRef.current = boundProjectName;
    if (boundProjectName && boundProjectName !== prev) {
      setActiveTabId('engineering');
      return;
    }
    if (!boundProjectName && prev) {
      setActiveTabId((current) => (current === 'engineering' ? 'featured' : current));
    }
  }, [boundProjectName]);

  const activeTab = useMemo(() => getCodeLaunchpadTab(activeTabId), [activeTabId]);

  const handleCardClick = useCallback(
    (card: CodeCardItem) => {
      onSelectCard(card.id);
      const projectLabel = boundProjectName || t('codeLaunchpad.defaultProjectFallback');
      const prompt = card.usesProjectContext
        ? t(card.promptKey, { project: projectLabel })
        : t(card.promptKey);
      fillOfficeComposerDraft({
        text: prompt,
        replace: true,
        fromOfficeExample: true,
        selectRange: findFirstTemplateSlot(prompt),
      });
    },
    [boundProjectName, onSelectCard, t],
  );

  const contextHint = boundProjectName
    ? t('codeLaunchpad.contextBoundProject', { project: boundProjectName })
    : activeTabId === 'engineering'
      ? t('codeLaunchpad.contextEngineeringHint')
      : t('codeLaunchpad.contextCreateHint');

  return (
    <section
      className="code-launchpad"
      aria-label={t('codeLaunchpad.sectionLabel')}
      data-testid="code-launchpad"
    >
      <div className="code-launchpad__head">
        <div
          className="code-launchpad__tabs"
          role="tablist"
          aria-label={t('codeLaunchpad.sectionLabel')}
          data-testid="code-launchpad-tabs"
        >
          {CODE_LAUNCHPAD_TABS.map((tab) => {
            const isActive = tab.id === activeTab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                className={`code-launchpad__tab${isActive ? ' is-active' : ''}`}
                data-testid={`code-launchpad-tab-${tab.id}`}
                onClick={() => setActiveTabId(tab.id)}
              >
                {t(tab.labelKey)}
              </button>
            );
          })}
        </div>
        <span className="code-launchpad__context" data-testid="code-launchpad-context">
          {contextHint}
        </span>
      </div>

      <div className="code-launchpad__grid" data-testid="code-launchpad-cards">
        {activeTab.cards.map((card) => {
          const isSelected = selectedCardId === card.id;
          return (
            <button
              key={card.id}
              type="button"
              className={`code-proto-card${isSelected ? ' is-selected' : ''}`}
              data-testid={`code-launchpad-card-${card.id}`}
              onClick={() => handleCardClick(card)}
            >
              <div className="code-proto-card__stage">
                <CodeMiniPreview kind={card.preview} />
              </div>
              <div className="code-proto-card__body">
                <div className="code-proto-card__title-row">
                  <span className="code-proto-card__title">{t(card.titleKey)}</span>
                  <ArrowUpRight
                    size={13}
                    className="code-proto-card__arrow"
                    aria-hidden="true"
                  />
                </div>
                <span className="code-proto-card__desc">{t(card.descKey)}</span>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
