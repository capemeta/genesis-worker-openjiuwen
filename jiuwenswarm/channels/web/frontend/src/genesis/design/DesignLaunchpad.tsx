import { Fragment, useCallback } from 'react';
import { ArrowUpRight, Play } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { fillOfficeComposerDraft } from '../office/officeChatBridge';
import {
  DESIGN_LAUNCHPAD_CASES,
  DESIGN_PIPELINE_STEP_KEYS,
  findFirstTemplateSlot,
  type DesignCaseItem,
} from './designCases';
import { DesignArtwork } from './DesignArtworks';
import './DesignLaunchpad.css';

export interface DesignLaunchpadProps {
  selectedCaseId: string | null;
  onSelectCase: (caseId: string | null) => void;
}

export function DesignLaunchpad({
  selectedCaseId,
  onSelectCase,
}: DesignLaunchpadProps) {
  const { t } = useTranslation();

  const handleCaseClick = useCallback(
    (item: DesignCaseItem) => {
      onSelectCase(item.id);
      const prompt = t(item.promptKey);
      fillOfficeComposerDraft({
        text: prompt,
        replace: true,
        fromOfficeExample: true,
        selectRange: findFirstTemplateSlot(prompt),
      });
    },
    [onSelectCase, t],
  );

  return (
    <section
      className="design-launchpad"
      aria-label={t('designLaunchpad.sectionLabel')}
      data-testid="design-launchpad"
    >
      <div className="design-launchpad__head">
        <span className="design-launchpad__title">{t('designLaunchpad.heading')}</span>
        <div
          className="design-launchpad__pipeline"
          aria-label={t('designLaunchpad.pipelineLabel')}
          data-testid="design-launchpad-pipeline"
        >
          {DESIGN_PIPELINE_STEP_KEYS.map((key, index) => (
            <Fragment key={key}>
              {index > 0 ? (
                <span className="design-launchpad__sep" aria-hidden="true">
                  ›
                </span>
              ) : null}
              <span className="design-launchpad__step">{t(key)}</span>
            </Fragment>
          ))}
        </div>
      </div>

      <div className="design-launchpad__grid" data-testid="design-launchpad-cases">
        {DESIGN_LAUNCHPAD_CASES.map((item) => {
          const isSelected = selectedCaseId === item.id;
          return (
            <button
              key={item.id}
              type="button"
              className={`design-card${isSelected ? ' is-selected' : ''}`}
              data-testid={`design-launchpad-card-${item.id}`}
              onClick={() => handleCaseClick(item)}
            >
              <div className="design-card__frame">
                <DesignArtwork kind={item.artwork} />
                <div className="design-card__overlay" aria-hidden="true">
                  <div className="design-card__badges">
                    <span className="design-card__pill">{item.ratio}</span>
                    <span className="design-card__pill">{item.duration}</span>
                  </div>
                  <span className="design-card__cue">
                    <Play size={9} fill="currentColor" strokeWidth={2} />
                    <span>{t('designLaunchpad.seedScript')}</span>
                  </span>
                </div>
              </div>
              <div className="design-card__body">
                <div className="design-card__title-row">
                  <span className="design-card__title">{t(item.titleKey)}</span>
                  <ArrowUpRight
                    size={13}
                    className="design-card__arrow"
                    aria-hidden="true"
                  />
                </div>
                <span className="design-card__desc">{t(item.descKey)}</span>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
