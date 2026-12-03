/**
 * Format-aware quick-refinement presets for the ArtifactsPanel "Refine" workflow.
 * Each preset targets the currently previewed artifact and asks the agent to update
 * the deliverable in place (or emit a revised version) and re-deliver it.
 */

import { previewKind, type PreviewKind } from '../../components/ArtifactsPanel/filePreviewModel';

export interface ArtifactRefinePreset {
  id: string;
  labelKey: string;
  instructionKey: string;
}

const PRESETS_BY_KIND: Record<string, readonly ArtifactRefinePreset[]> = {
  presentation: [
    {
      id: 'ppt-concise',
      labelKey: 'artifacts.office.refinePresets.pptConcise.label',
      instructionKey: 'artifacts.office.refinePresets.pptConcise.instruction',
    },
    {
      id: 'ppt-visual',
      labelKey: 'artifacts.office.refinePresets.pptVisual.label',
      instructionKey: 'artifacts.office.refinePresets.pptVisual.instruction',
    },
    {
      id: 'ppt-summary',
      labelKey: 'artifacts.office.refinePresets.pptSummary.label',
      instructionKey: 'artifacts.office.refinePresets.pptSummary.instruction',
    },
  ],
  spreadsheet: [
    {
      id: 'xlsx-summary',
      labelKey: 'artifacts.office.refinePresets.xlsxSummary.label',
      instructionKey: 'artifacts.office.refinePresets.xlsxSummary.instruction',
    },
    {
      id: 'xlsx-chart',
      labelKey: 'artifacts.office.refinePresets.xlsxChart.label',
      instructionKey: 'artifacts.office.refinePresets.xlsxChart.instruction',
    },
    {
      id: 'xlsx-check',
      labelKey: 'artifacts.office.refinePresets.xlsxCheck.label',
      instructionKey: 'artifacts.office.refinePresets.xlsxCheck.instruction',
    },
  ],
  docx: [
    {
      id: 'docx-executive',
      labelKey: 'artifacts.office.refinePresets.docxExecutive.label',
      instructionKey: 'artifacts.office.refinePresets.docxExecutive.instruction',
    },
    {
      id: 'docx-tone',
      labelKey: 'artifacts.office.refinePresets.docxTone.label',
      instructionKey: 'artifacts.office.refinePresets.docxTone.instruction',
    },
    {
      id: 'docx-layout',
      labelKey: 'artifacts.office.refinePresets.docxLayout.label',
      instructionKey: 'artifacts.office.refinePresets.docxLayout.instruction',
    },
  ],
  markdown: [
    {
      id: 'md-concise',
      labelKey: 'artifacts.office.refinePresets.mdConcise.label',
      instructionKey: 'artifacts.office.refinePresets.mdConcise.instruction',
    },
    {
      id: 'md-export-docx',
      labelKey: 'artifacts.office.refinePresets.mdExportDocx.label',
      instructionKey: 'artifacts.office.refinePresets.mdExportDocx.instruction',
    },
    {
      id: 'md-action-items',
      labelKey: 'artifacts.office.refinePresets.mdActionItems.label',
      instructionKey: 'artifacts.office.refinePresets.mdActionItems.instruction',
    },
  ],
  default: [
    {
      id: 'generic-polish',
      labelKey: 'artifacts.office.refinePresets.genericPolish.label',
      instructionKey: 'artifacts.office.refinePresets.genericPolish.instruction',
    },
    {
      id: 'generic-summarize',
      labelKey: 'artifacts.office.refinePresets.genericSummarize.label',
      instructionKey: 'artifacts.office.refinePresets.genericSummarize.instruction',
    },
  ],
};

export function getArtifactRefinePresets(file: { name: string; mimeType?: string }): readonly ArtifactRefinePreset[] {
  const kind: PreviewKind = previewKind(file);
  if (kind in PRESETS_BY_KIND) {
    return PRESETS_BY_KIND[kind];
  }
  return PRESETS_BY_KIND.default;
}

export function buildArtifactRefinePrompt(
  artifact: { name: string; path?: string },
  instruction: string,
  lang: string,
): string {
  const cleanInstruction = instruction.trim();
  const ref = artifact.path ? `${artifact.name}（${artifact.path}）` : artifact.name;
  const isEn = lang.toLowerCase().startsWith('en');
  if (isEn) {
    const enRef = artifact.path ? `${artifact.name} (${artifact.path})` : artifact.name;
    return `Please refine the deliverable ${enRef}: ${cleanInstruction} Keep the formatting clean and send back the updated file when finished.`;
  }
  return `请基于当前产物 ${ref} 进行微调：${cleanInstruction}。修改完成后请重新交付最新文件。`;
}
