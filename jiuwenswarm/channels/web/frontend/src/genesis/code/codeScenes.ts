/**
 * Code mode launchpad scenarios (category tabs + visual prototype cards).
 * Mirrors OfficeLaunchpad's `[default]` prompt slot convention so every card
 * fills an immediately runnable prompt into InputArea.
 */

import {
  findFirstTemplateSlot,
  stripOfficeTemplateBrackets,
} from '../office/officeScenes';

export { findFirstTemplateSlot, stripOfficeTemplateBrackets };

export type CodeTabId =
  | 'featured'
  | 'webapp'
  | 'dashboard'
  | 'tool'
  | 'game'
  | 'engineering';

export type CodePreviewKind =
  | 'landing'
  | 'dashboard'
  | 'tool'
  | 'game'
  | 'portfolio'
  | 'form'
  | 'docs'
  | 'arch'
  | 'diff'
  | 'feature'
  | 'tests';

export interface CodeCardItem {
  id: string;
  tabId: CodeTabId;
  preview: CodePreviewKind;
  titleKey: string;
  descKey: string;
  promptKey: string;
  /** True when the prompt interpolates `{{project}}` for an existing local repo. */
  usesProjectContext?: boolean;
}

export interface CodeTabDefinition {
  id: CodeTabId;
  labelKey: string;
  cards: readonly CodeCardItem[];
}

export interface CodeProjectCandidate {
  project_id?: string | null;
  name?: string | null;
  is_default?: boolean;
}

export const CODE_LAUNCHPAD_TABS: readonly CodeTabDefinition[] = [
  {
    id: 'featured',
    labelKey: 'codeLaunchpad.tabs.featured',
    cards: [
      {
        id: 'featured-landing',
        tabId: 'featured',
        preview: 'landing',
        titleKey: 'codeLaunchpad.cards.landing.title',
        descKey: 'codeLaunchpad.cards.landing.desc',
        promptKey: 'codeLaunchpad.cards.landing.prompt',
      },
      {
        id: 'featured-dashboard',
        tabId: 'featured',
        preview: 'dashboard',
        titleKey: 'codeLaunchpad.cards.dashboard.title',
        descKey: 'codeLaunchpad.cards.dashboard.desc',
        promptKey: 'codeLaunchpad.cards.dashboard.prompt',
      },
      {
        id: 'featured-tool',
        tabId: 'featured',
        preview: 'tool',
        titleKey: 'codeLaunchpad.cards.pomodoro.title',
        descKey: 'codeLaunchpad.cards.pomodoro.desc',
        promptKey: 'codeLaunchpad.cards.pomodoro.prompt',
      },
      {
        id: 'featured-game',
        tabId: 'featured',
        preview: 'game',
        titleKey: 'codeLaunchpad.cards.memoryGame.title',
        descKey: 'codeLaunchpad.cards.memoryGame.desc',
        promptKey: 'codeLaunchpad.cards.memoryGame.prompt',
      },
    ],
  },
  {
    id: 'webapp',
    labelKey: 'codeLaunchpad.tabs.webapp',
    cards: [
      {
        id: 'webapp-landing',
        tabId: 'webapp',
        preview: 'landing',
        titleKey: 'codeLaunchpad.cards.landing.title',
        descKey: 'codeLaunchpad.cards.landing.desc',
        promptKey: 'codeLaunchpad.cards.landing.prompt',
      },
      {
        id: 'webapp-portfolio',
        tabId: 'webapp',
        preview: 'portfolio',
        titleKey: 'codeLaunchpad.cards.portfolio.title',
        descKey: 'codeLaunchpad.cards.portfolio.desc',
        promptKey: 'codeLaunchpad.cards.portfolio.prompt',
      },
      {
        id: 'webapp-event-form',
        tabId: 'webapp',
        preview: 'form',
        titleKey: 'codeLaunchpad.cards.eventForm.title',
        descKey: 'codeLaunchpad.cards.eventForm.desc',
        promptKey: 'codeLaunchpad.cards.eventForm.prompt',
      },
      {
        id: 'webapp-docs-hub',
        tabId: 'webapp',
        preview: 'docs',
        titleKey: 'codeLaunchpad.cards.docsHub.title',
        descKey: 'codeLaunchpad.cards.docsHub.desc',
        promptKey: 'codeLaunchpad.cards.docsHub.prompt',
      },
    ],
  },
  {
    id: 'dashboard',
    labelKey: 'codeLaunchpad.tabs.dashboard',
    cards: [
      {
        id: 'dashboard-business',
        tabId: 'dashboard',
        preview: 'dashboard',
        titleKey: 'codeLaunchpad.cards.dashboard.title',
        descKey: 'codeLaunchpad.cards.dashboard.desc',
        promptKey: 'codeLaunchpad.cards.dashboard.prompt',
      },
      {
        id: 'dashboard-sprint',
        tabId: 'dashboard',
        preview: 'tool',
        titleKey: 'codeLaunchpad.cards.sprintBoard.title',
        descKey: 'codeLaunchpad.cards.sprintBoard.desc',
        promptKey: 'codeLaunchpad.cards.sprintBoard.prompt',
      },
      {
        id: 'dashboard-monitor',
        tabId: 'dashboard',
        preview: 'tests',
        titleKey: 'codeLaunchpad.cards.serviceMonitor.title',
        descKey: 'codeLaunchpad.cards.serviceMonitor.desc',
        promptKey: 'codeLaunchpad.cards.serviceMonitor.prompt',
      },
      {
        id: 'dashboard-budget',
        tabId: 'dashboard',
        preview: 'landing',
        titleKey: 'codeLaunchpad.cards.budgetBoard.title',
        descKey: 'codeLaunchpad.cards.budgetBoard.desc',
        promptKey: 'codeLaunchpad.cards.budgetBoard.prompt',
      },
    ],
  },
  {
    id: 'tool',
    labelKey: 'codeLaunchpad.tabs.tool',
    cards: [
      {
        id: 'tool-pomodoro',
        tabId: 'tool',
        preview: 'tool',
        titleKey: 'codeLaunchpad.cards.pomodoro.title',
        descKey: 'codeLaunchpad.cards.pomodoro.desc',
        promptKey: 'codeLaunchpad.cards.pomodoro.prompt',
      },
      {
        id: 'tool-markdown',
        tabId: 'tool',
        preview: 'docs',
        titleKey: 'codeLaunchpad.cards.markdownEditor.title',
        descKey: 'codeLaunchpad.cards.markdownEditor.desc',
        promptKey: 'codeLaunchpad.cards.markdownEditor.prompt',
      },
      {
        id: 'tool-json-diff',
        tabId: 'tool',
        preview: 'feature',
        titleKey: 'codeLaunchpad.cards.jsonToolkit.title',
        descKey: 'codeLaunchpad.cards.jsonToolkit.desc',
        promptKey: 'codeLaunchpad.cards.jsonToolkit.prompt',
      },
      {
        id: 'tool-pricing',
        tabId: 'tool',
        preview: 'form',
        titleKey: 'codeLaunchpad.cards.pricingCalc.title',
        descKey: 'codeLaunchpad.cards.pricingCalc.desc',
        promptKey: 'codeLaunchpad.cards.pricingCalc.prompt',
      },
    ],
  },
  {
    id: 'game',
    labelKey: 'codeLaunchpad.tabs.game',
    cards: [
      {
        id: 'game-memory',
        tabId: 'game',
        preview: 'game',
        titleKey: 'codeLaunchpad.cards.memoryGame.title',
        descKey: 'codeLaunchpad.cards.memoryGame.desc',
        promptKey: 'codeLaunchpad.cards.memoryGame.prompt',
      },
      {
        id: 'game-island',
        tabId: 'game',
        preview: 'portfolio',
        titleKey: 'codeLaunchpad.cards.pixelIsland.title',
        descKey: 'codeLaunchpad.cards.pixelIsland.desc',
        promptKey: 'codeLaunchpad.cards.pixelIsland.prompt',
      },
      {
        id: 'game-2048',
        tabId: 'game',
        preview: 'dashboard',
        titleKey: 'codeLaunchpad.cards.puzzle2048.title',
        descKey: 'codeLaunchpad.cards.puzzle2048.desc',
        promptKey: 'codeLaunchpad.cards.puzzle2048.prompt',
      },
      {
        id: 'game-typing',
        tabId: 'game',
        preview: 'diff',
        titleKey: 'codeLaunchpad.cards.codeTyping.title',
        descKey: 'codeLaunchpad.cards.codeTyping.desc',
        promptKey: 'codeLaunchpad.cards.codeTyping.prompt',
      },
    ],
  },
  {
    id: 'engineering',
    labelKey: 'codeLaunchpad.tabs.engineering',
    cards: [
      {
        id: 'eng-arch',
        tabId: 'engineering',
        preview: 'arch',
        titleKey: 'codeLaunchpad.cards.engArch.title',
        descKey: 'codeLaunchpad.cards.engArch.desc',
        promptKey: 'codeLaunchpad.cards.engArch.prompt',
        usesProjectContext: true,
      },
      {
        id: 'eng-bugfix',
        tabId: 'engineering',
        preview: 'diff',
        titleKey: 'codeLaunchpad.cards.engBugfix.title',
        descKey: 'codeLaunchpad.cards.engBugfix.desc',
        promptKey: 'codeLaunchpad.cards.engBugfix.prompt',
        usesProjectContext: true,
      },
      {
        id: 'eng-feature',
        tabId: 'engineering',
        preview: 'feature',
        titleKey: 'codeLaunchpad.cards.engFeature.title',
        descKey: 'codeLaunchpad.cards.engFeature.desc',
        promptKey: 'codeLaunchpad.cards.engFeature.prompt',
        usesProjectContext: true,
      },
      {
        id: 'eng-tests',
        tabId: 'engineering',
        preview: 'tests',
        titleKey: 'codeLaunchpad.cards.engTests.title',
        descKey: 'codeLaunchpad.cards.engTests.desc',
        promptKey: 'codeLaunchpad.cards.engTests.prompt',
        usesProjectContext: true,
      },
    ],
  },
];

export function getCodeLaunchpadTab(tabId: CodeTabId | null | undefined): CodeTabDefinition {
  if (!tabId) return CODE_LAUNCHPAD_TABS[0];
  return CODE_LAUNCHPAD_TABS.find((tab) => tab.id === tabId) ?? CODE_LAUNCHPAD_TABS[0];
}

export function getCodeLaunchpadDefaultTab(hasBoundProject: boolean): CodeTabId {
  return hasBoundProject ? 'engineering' : 'featured';
}

export function resolveCodeProjectDisplayName(
  project: CodeProjectCandidate | null | undefined,
): string | null {
  if (!project) return null;
  if (
    project.is_default ||
    project.project_id === 'default' ||
    project.project_id === 'default_code'
  ) {
    return null;
  }
  const trimmed = project.name?.trim() ?? '';
  return trimmed.length > 0 ? trimmed : null;
}
