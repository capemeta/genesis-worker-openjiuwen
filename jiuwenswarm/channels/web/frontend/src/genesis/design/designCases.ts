/**
 * Design mode launchpad showcase cases (4-up cinema gallery).
 * Uses the shared `[default]` prompt slot convention so clicking any card
 * seeds an immediately runnable director brief into InputArea.
 */

import {
  findFirstTemplateSlot,
  stripOfficeTemplateBrackets,
} from '../office/officeScenes';

export { findFirstTemplateSlot, stripOfficeTemplateBrackets };

export type DesignArtworkKind = 'commercial' | 'anime' | 'guofeng' | 'scifi';

export interface DesignCaseItem {
  id: string;
  artwork: DesignArtworkKind;
  ratio: string;
  duration: string;
  titleKey: string;
  descKey: string;
  promptKey: string;
}

export const DESIGN_PIPELINE_STEP_KEYS = [
  'designLaunchpad.pipeline.brief',
  'designLaunchpad.pipeline.character',
  'designLaunchpad.pipeline.scene',
  'designLaunchpad.pipeline.storyboard',
  'designLaunchpad.pipeline.compose',
] as const;

export const DESIGN_LAUNCHPAD_CASES: readonly DesignCaseItem[] = [
  {
    id: 'commercial',
    artwork: 'commercial',
    ratio: '16:9',
    duration: '15s',
    titleKey: 'designLaunchpad.cases.commercial.title',
    descKey: 'designLaunchpad.cases.commercial.desc',
    promptKey: 'designLaunchpad.cases.commercial.prompt',
  },
  {
    id: 'anime',
    artwork: 'anime',
    ratio: '16:9',
    duration: '20s',
    titleKey: 'designLaunchpad.cases.anime.title',
    descKey: 'designLaunchpad.cases.anime.desc',
    promptKey: 'designLaunchpad.cases.anime.prompt',
  },
  {
    id: 'guofeng',
    artwork: 'guofeng',
    ratio: '9:16',
    duration: '15s',
    titleKey: 'designLaunchpad.cases.guofeng.title',
    descKey: 'designLaunchpad.cases.guofeng.desc',
    promptKey: 'designLaunchpad.cases.guofeng.prompt',
  },
  {
    id: 'scifi',
    artwork: 'scifi',
    ratio: '21:9',
    duration: '20s',
    titleKey: 'designLaunchpad.cases.scifi.title',
    descKey: 'designLaunchpad.cases.scifi.desc',
    promptKey: 'designLaunchpad.cases.scifi.prompt',
  },
];
