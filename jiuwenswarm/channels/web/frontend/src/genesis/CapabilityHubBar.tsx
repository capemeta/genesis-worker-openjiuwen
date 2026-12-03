import { useTranslation } from 'react-i18next';
import './CapabilityHubBar.css';

export type CapabilityNavKey = 'agents' | 'skills' | 'connectorMarket';

const PERSONAL_CAPABILITY_TABS: readonly { key: CapabilityNavKey; labelKey: string }[] = [
  { key: 'agents', labelKey: 'nav.agent' },
  { key: 'skills', labelKey: 'nav.skills' },
  { key: 'connectorMarket', labelKey: 'nav.connectorMarket' },
];

const TEAM_CAPABILITY_TABS: readonly { key: CapabilityNavKey; labelKey: string }[] = [
  { key: 'agents', labelKey: 'jiuwenmate.nav.plaza' },
  { key: 'skills', labelKey: 'jiuwenmate.nav.skills' },
  { key: 'connectorMarket', labelKey: 'jiuwenmate.nav.extensions' },
];

export function isCapabilityNavKey(nav: string): nav is CapabilityNavKey {
  return nav === 'agents' || nav === 'skills' || nav === 'connectorMarket';
}

export function isTeamCapabilityNavKey(nav: string): nav is CapabilityNavKey {
  return isCapabilityNavKey(nav);
}

export interface CapabilityHubBarProps {
  activeNav: CapabilityNavKey;
  variant?: 'personal' | 'team';
  hiddenNavItems?: readonly string[];
  onNavigate: (nav: CapabilityNavKey) => void;
}

export function CapabilityHubBar({
  activeNav,
  variant = 'personal',
  hiddenNavItems = [],
  onNavigate,
}: CapabilityHubBarProps) {
  const { t } = useTranslation();
  const sourceTabs = variant === 'team' ? TEAM_CAPABILITY_TABS : PERSONAL_CAPABILITY_TABS;
  const tabs = sourceTabs.filter((item) => !hiddenNavItems.includes(item.key));

  if (tabs.length <= 1) return null;

  const hubTitle = t('genesis.capabilityHub.title');

  return (
    <div className="genesis-capability-bar" data-testid="genesis-capability-bar" data-variant={variant}>
      <div className="genesis-capability-bar__inner" role="tablist" aria-label={hubTitle}>
        <span className="genesis-capability-bar__eyebrow">{hubTitle}</span>
        <span className="genesis-capability-bar__divider" aria-hidden />
        <div className="genesis-capability-bar__tabs">
          {tabs.map((tab) => {
            const active = tab.key === activeNav;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={active}
                className={`genesis-capability-bar__tab${active ? ' is-active' : ''}`}
                onClick={() => onNavigate(tab.key)}
                data-testid={`genesis-capability-tab-${tab.key}`}
              >
                {t(tab.labelKey)}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
