/**
 * Decoupled bridge connecting Genesis Office components (OfficeLaunchpad,
 * ArtifactsPanel quick-refinement bar) to the active ChatPanel / InputArea.
 */

import type { LocalFilePick } from '../../features/workspace/localFilePicker';
import type { OfficeSceneId } from './officeScenes';

export interface OfficeComposerDraftPayload {
  text: string;
  replace?: boolean;
  picks?: LocalFilePick[];
  selectRange?: { start: number; end: number };
  /** Marks this draft as seeded from an office example so `[value]` brackets are cleaned on send. */
  fromOfficeExample?: boolean;
  /** Triggers the native/browser attachment picker immediately after filling the draft. */
  openAttachmentPicker?: boolean;
  sceneId?: OfficeSceneId | null;
  /** Builtin or installed skill name inserted via InputArea's native skill chip. */
  skillName?: string;
}

export interface OfficeSendPayload {
  text: string;
  sceneId?: OfficeSceneId | null;
}

type DraftHandler = (payload: OfficeComposerDraftPayload) => void;
type SendHandler = (payload: OfficeSendPayload) => void | Promise<void>;

let draftHandler: DraftHandler | null = null;
let sendHandler: SendHandler | null = null;
const pendingDrafts: OfficeComposerDraftPayload[] = [];

export function registerOfficeDraftHandler(handler: DraftHandler): () => void {
  draftHandler = handler;
  if (pendingDrafts.length > 0) {
    const queued = pendingDrafts.splice(0, pendingDrafts.length);
    for (const item of queued) {
      handler(item);
    }
  }
  return () => {
    if (draftHandler === handler) draftHandler = null;
  };
}

export function registerOfficeSendHandler(handler: SendHandler): () => void {
  sendHandler = handler;
  return () => {
    if (sendHandler === handler) sendHandler = null;
  };
}

export function fillOfficeComposerDraft(payload: OfficeComposerDraftPayload): void {
  if (draftHandler) {
    draftHandler(payload);
    return;
  }
  pendingDrafts.push(payload);
}

export function sendOfficePrompt(payload: OfficeSendPayload): boolean {
  if (!payload.text.trim()) return false;
  if (sendHandler) {
    void sendHandler(payload);
    return true;
  }
  fillOfficeComposerDraft({ text: payload.text, replace: true, sceneId: payload.sceneId });
  return false;
}
