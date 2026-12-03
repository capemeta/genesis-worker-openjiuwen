import { useId } from 'react';
import { ArrowLeftRight, Briefcase, Users } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { GenesisDockHoverCard, useGenesisDockHoverCard } from './GenesisDockHoverCard';
import './GenesisModeSwitcher.css';

export interface GenesisModeSwitcherProps {
  /** Current active product mode. */
  mode: 'personal' | 'team';
  /** Toggles between Task Workspace (personal) and Digital Employees (team) mode. */
  onToggle: () => void;
}

export function GenesisModeSwitcher({ mode, onToggle }: GenesisModeSwitcherProps) {
  const { t } = useTranslation();
  const hoverCardId = useId();
  const { open, triggerRef, triggerProps, hideNow } = useGenesisDockHoverCard();

  const isPersonal = mode === 'personal';
  const personalLabel = t('jiuwenmate.mode.personal');
  const teamLabel = t('jiuwenmate.mode.enter');
  const currentSpaceLabel = isPersonal ? personalLabel : teamLabel;
  const railLabel = isPersonal ? t('genesis.mode.teamRail') : t('genesis.mode.personalRail');
  const isMultiline = railLabel.includes('\n');
  const tooltip = isPersonal
    ? t('genesis.mode.toTeamTooltip', { personal: personalLabel, team: teamLabel })
    : t('genesis.mode.toPersonalTooltip', { personal: personalLabel, team: teamLabel });
  const cardTitle = isPersonal
    ? t('genesis.mode.cardToTeamTitle', { team: teamLabel })
    : t('genesis.mode.cardToPersonalTitle', { personal: personalLabel });
  const cardDesc = isPersonal
    ? t('genesis.mode.cardToTeamDesc')
    : t('genesis.mode.cardToPersonalDesc');

  const handleToggle = () => {
    hideNow();
    onToggle();
  };

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className={`genesis-mode-dock genesis-mode-dock--${mode}${isMultiline ? ' genesis-mode-dock--multiline' : ''}`}
        aria-pressed={!isPersonal}
        aria-label={tooltip}
        aria-describedby={open ? hoverCardId : undefined}
        onClick={handleToggle}
        data-testid="session-sidebar-jiuwenmate-switch"
        data-mode={mode}
        {...triggerProps}
      >
        <span className="genesis-mode-dock__icon-wrap" aria-hidden>
          {isPersonal ? <Users size={16} strokeWidth={1.85} /> : <Briefcase size={16} strokeWidth={1.85} />}
          <span className="genesis-mode-dock__swap">
            <ArrowLeftRight size={9} strokeWidth={2.2} />
          </span>
        </span>
        <span className="genesis-mode-dock__label">{railLabel}</span>
      </button>

      <GenesisDockHoverCard
        open={open}
        triggerRef={triggerRef}
        id={hoverCardId}
        testId="genesis-mode-hover-card"
      >
        <div className="genesis-dock-hover-card__head">
          <span className="genesis-dock-hover-card__title">{cardTitle}</span>
          <span className="genesis-dock-hover-card__tag">
            {t('genesis.mode.currentSpaceTag', { space: currentSpaceLabel })}
          </span>
        </div>
        <div className="genesis-dock-hover-card__desc">{cardDesc}</div>
      </GenesisDockHoverCard>
    </>
  );
}
