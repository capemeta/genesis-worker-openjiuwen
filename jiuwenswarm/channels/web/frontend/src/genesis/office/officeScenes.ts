/**
 * Office launchpad scenarios (capsule tabs + ready-to-send example prompts).
 * Every default example is immediately runnable as-is; editable defaults are
 * wrapped in `[...]` so users can either tweak them in place or press Enter
 * directly (brackets are stripped automatically on send for example drafts).
 */

export type OfficeSceneId =
  | 'ppt'
  | 'excel'
  | 'word'
  | 'weekly-report'
  | 'meeting-minutes'
  | 'batch-organize';

export type OfficeExampleAction = 'prompt' | 'attach_file' | 'pick_folder';

export interface OfficeExampleItem {
  id: string;
  sceneId: OfficeSceneId;
  /** Short single-line label shown in the example list below the composer */
  labelKey: string;
  /** Full ready-to-send prompt filled into the composer (with `[default]` slots) */
  promptKey: string;
  action: OfficeExampleAction;
}

export interface OfficeSceneDefinition {
  id: OfficeSceneId;
  /** Builtin capability slug under workswarm-builtin/references/capabilities/ */
  capabilitySlug: string;
  /** Short chip badge shown inside the composer when this scene is active (e.g. pptx) */
  chipLabelKey: string;
  /** Capsule button label */
  titleKey: string;
  /** Placeholder hint when this scene is selected and composer is empty */
  placeholderKey: string;
  /** Sample filename for rendering native FileIcon when applicable */
  sampleFileName?: string;
  examples: readonly OfficeExampleItem[];
}

export const OFFICE_SCENES: readonly OfficeSceneDefinition[] = [
  {
    id: 'ppt',
    capabilitySlug: 'pptx-generator',
    chipLabelKey: 'officeLaunchpad.scenes.ppt.chip',
    titleKey: 'officeLaunchpad.scenes.ppt.title',
    placeholderKey: 'officeLaunchpad.scenes.ppt.placeholder',
    sampleFileName: 'presentation.pptx',
    examples: [
      {
        id: 'ppt-annual-summary',
        sceneId: 'ppt',
        labelKey: 'officeLaunchpad.scenes.ppt.examples.annual.label',
        promptKey: 'officeLaunchpad.scenes.ppt.examples.annual.prompt',
        action: 'prompt',
      },
      {
        id: 'ppt-ai-trends',
        sceneId: 'ppt',
        labelKey: 'officeLaunchpad.scenes.ppt.examples.aiTrends.label',
        promptKey: 'officeLaunchpad.scenes.ppt.examples.aiTrends.prompt',
        action: 'prompt',
      },
      {
        id: 'ppt-onboarding',
        sceneId: 'ppt',
        labelKey: 'officeLaunchpad.scenes.ppt.examples.onboarding.label',
        promptKey: 'officeLaunchpad.scenes.ppt.examples.onboarding.prompt',
        action: 'prompt',
      },
      {
        id: 'ppt-from-file',
        sceneId: 'ppt',
        labelKey: 'officeLaunchpad.scenes.ppt.examples.fromFile.label',
        promptKey: 'officeLaunchpad.scenes.ppt.examples.fromFile.prompt',
        action: 'attach_file',
      },
    ],
  },
  {
    id: 'excel',
    capabilitySlug: 'xlsx',
    chipLabelKey: 'officeLaunchpad.scenes.excel.chip',
    titleKey: 'officeLaunchpad.scenes.excel.title',
    placeholderKey: 'officeLaunchpad.scenes.excel.placeholder',
    sampleFileName: 'workbook.xlsx',
    examples: [
      {
        id: 'excel-sales-demo',
        sceneId: 'excel',
        labelKey: 'officeLaunchpad.scenes.excel.examples.sales.label',
        promptKey: 'officeLaunchpad.scenes.excel.examples.sales.prompt',
        action: 'prompt',
      },
      {
        id: 'excel-budget',
        sceneId: 'excel',
        labelKey: 'officeLaunchpad.scenes.excel.examples.budget.label',
        promptKey: 'officeLaunchpad.scenes.excel.examples.budget.prompt',
        action: 'prompt',
      },
      {
        id: 'excel-tracker',
        sceneId: 'excel',
        labelKey: 'officeLaunchpad.scenes.excel.examples.tracker.label',
        promptKey: 'officeLaunchpad.scenes.excel.examples.tracker.prompt',
        action: 'prompt',
      },
      {
        id: 'excel-from-file',
        sceneId: 'excel',
        labelKey: 'officeLaunchpad.scenes.excel.examples.fromFile.label',
        promptKey: 'officeLaunchpad.scenes.excel.examples.fromFile.prompt',
        action: 'attach_file',
      },
    ],
  },
  {
    id: 'word',
    capabilitySlug: 'docx-pro',
    chipLabelKey: 'officeLaunchpad.scenes.word.chip',
    titleKey: 'officeLaunchpad.scenes.word.title',
    placeholderKey: 'officeLaunchpad.scenes.word.placeholder',
    sampleFileName: 'document.docx',
    examples: [
      {
        id: 'word-proposal',
        sceneId: 'word',
        labelKey: 'officeLaunchpad.scenes.word.examples.proposal.label',
        promptKey: 'officeLaunchpad.scenes.word.examples.proposal.prompt',
        action: 'prompt',
      },
      {
        id: 'word-policy',
        sceneId: 'word',
        labelKey: 'officeLaunchpad.scenes.word.examples.policy.label',
        promptKey: 'officeLaunchpad.scenes.word.examples.policy.prompt',
        action: 'prompt',
      },
      {
        id: 'word-quarterly',
        sceneId: 'word',
        labelKey: 'officeLaunchpad.scenes.word.examples.quarterly.label',
        promptKey: 'officeLaunchpad.scenes.word.examples.quarterly.prompt',
        action: 'prompt',
      },
      {
        id: 'word-from-file',
        sceneId: 'word',
        labelKey: 'officeLaunchpad.scenes.word.examples.fromFile.label',
        promptKey: 'officeLaunchpad.scenes.word.examples.fromFile.prompt',
        action: 'attach_file',
      },
    ],
  },
  {
    id: 'weekly-report',
    capabilitySlug: 'weekly-report',
    chipLabelKey: 'officeLaunchpad.scenes.weeklyReport.chip',
    titleKey: 'officeLaunchpad.scenes.weeklyReport.title',
    placeholderKey: 'officeLaunchpad.scenes.weeklyReport.placeholder',
    examples: [
      {
        id: 'weekly-pm',
        sceneId: 'weekly-report',
        labelKey: 'officeLaunchpad.scenes.weeklyReport.examples.pmWeekly.label',
        promptKey: 'officeLaunchpad.scenes.weeklyReport.examples.pmWeekly.prompt',
        action: 'prompt',
      },
      {
        id: 'weekly-monthly-exec',
        sceneId: 'weekly-report',
        labelKey: 'officeLaunchpad.scenes.weeklyReport.examples.monthlyExec.label',
        promptKey: 'officeLaunchpad.scenes.weeklyReport.examples.monthlyExec.prompt',
        action: 'prompt',
      },
      {
        id: 'weekly-template',
        sceneId: 'weekly-report',
        labelKey: 'officeLaunchpad.scenes.weeklyReport.examples.template.label',
        promptKey: 'officeLaunchpad.scenes.weeklyReport.examples.template.prompt',
        action: 'prompt',
      },
      {
        id: 'weekly-from-file',
        sceneId: 'weekly-report',
        labelKey: 'officeLaunchpad.scenes.weeklyReport.examples.fromFile.label',
        promptKey: 'officeLaunchpad.scenes.weeklyReport.examples.fromFile.prompt',
        action: 'attach_file',
      },
    ],
  },
  {
    id: 'meeting-minutes',
    capabilitySlug: 'meeting-minutes',
    chipLabelKey: 'officeLaunchpad.scenes.meetingMinutes.chip',
    titleKey: 'officeLaunchpad.scenes.meetingMinutes.title',
    placeholderKey: 'officeLaunchpad.scenes.meetingMinutes.placeholder',
    examples: [
      {
        id: 'minutes-demo',
        sceneId: 'meeting-minutes',
        labelKey: 'officeLaunchpad.scenes.meetingMinutes.examples.demo.label',
        promptKey: 'officeLaunchpad.scenes.meetingMinutes.examples.demo.prompt',
        action: 'prompt',
      },
      {
        id: 'minutes-template',
        sceneId: 'meeting-minutes',
        labelKey: 'officeLaunchpad.scenes.meetingMinutes.examples.template.label',
        promptKey: 'officeLaunchpad.scenes.meetingMinutes.examples.template.prompt',
        action: 'prompt',
      },
      {
        id: 'minutes-kickoff',
        sceneId: 'meeting-minutes',
        labelKey: 'officeLaunchpad.scenes.meetingMinutes.examples.kickoff.label',
        promptKey: 'officeLaunchpad.scenes.meetingMinutes.examples.kickoff.prompt',
        action: 'prompt',
      },
      {
        id: 'minutes-from-file',
        sceneId: 'meeting-minutes',
        labelKey: 'officeLaunchpad.scenes.meetingMinutes.examples.fromFile.label',
        promptKey: 'officeLaunchpad.scenes.meetingMinutes.examples.fromFile.prompt',
        action: 'attach_file',
      },
    ],
  },
  {
    id: 'batch-organize',
    capabilitySlug: 'batch-file-organizer',
    chipLabelKey: 'officeLaunchpad.scenes.batchOrganize.chip',
    titleKey: 'officeLaunchpad.scenes.batchOrganize.title',
    placeholderKey: 'officeLaunchpad.scenes.batchOrganize.placeholder',
    examples: [
      {
        id: 'org-downloads',
        sceneId: 'batch-organize',
        labelKey: 'officeLaunchpad.scenes.batchOrganize.examples.downloads.label',
        promptKey: 'officeLaunchpad.scenes.batchOrganize.examples.downloads.prompt',
        action: 'prompt',
      },
      {
        id: 'org-duplicates',
        sceneId: 'batch-organize',
        labelKey: 'officeLaunchpad.scenes.batchOrganize.examples.duplicates.label',
        promptKey: 'officeLaunchpad.scenes.batchOrganize.examples.duplicates.prompt',
        action: 'prompt',
      },
      {
        id: 'org-invoices',
        sceneId: 'batch-organize',
        labelKey: 'officeLaunchpad.scenes.batchOrganize.examples.invoices.label',
        promptKey: 'officeLaunchpad.scenes.batchOrganize.examples.invoices.prompt',
        action: 'prompt',
      },
      {
        id: 'org-pick-folder',
        sceneId: 'batch-organize',
        labelKey: 'officeLaunchpad.scenes.batchOrganize.examples.pickFolder.label',
        promptKey: 'officeLaunchpad.scenes.batchOrganize.examples.pickFolder.prompt',
        action: 'pick_folder',
      },
    ],
  },
];

/**
 * Curated cross-scenario examples shown when no specific capsule is selected,
 * replacing generic small-talk recommendations with immediate office tasks.
 */
export const FEATURED_OFFICE_EXAMPLES: readonly OfficeExampleItem[] = [
  OFFICE_SCENES[0].examples[0], // 10-page annual summary PPT
  OFFICE_SCENES[1].examples[0], // Regional sales Excel + charts
  OFFICE_SCENES[2].examples[0], // Project proposal Word doc
  OFFICE_SCENES[3].examples[0], // Weekly work report
];

export function getOfficeSceneById(id: OfficeSceneId | null | undefined): OfficeSceneDefinition | null {
  if (!id) return null;
  return OFFICE_SCENES.find(scene => scene.id === id) ?? null;
}

/**
 * Find the first editable `[default]` slot in an example prompt so the composer
 * can highlight it right away while still allowing immediate Enter to send.
 */
export function findFirstTemplateSlot(text: string): { start: number; end: number } | undefined {
  const match = /\[[^\[\]\n]+\]|【[^】\n]+】/.exec(text);
  if (!match || typeof match.index !== 'number') return undefined;
  return { start: match.index, end: match.index + match[0].length };
}

/**
 * Strip editable `[value]` / `【value】` template brackets right before sending
 * an example-seeded draft, while preserving Markdown links `[text](url)`.
 */
export function stripOfficeTemplateBrackets(text: string): string {
  return text
    .replace(/\[([^\[\]\n]+)\](?!\()/g, '$1')
    .replace(/【([^】\n]+)】/g, '$1');
}
