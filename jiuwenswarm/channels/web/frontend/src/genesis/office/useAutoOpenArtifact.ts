/**
 * Auto-open ArtifactsPanel when a brand-new previewable deliverable arrives
 * during an active conversation, with strict anti-interruption guards.
 */

import { useEffect, useRef } from 'react';
import type { ArtifactItem } from '../../components/ArtifactsPanel/artifactCollection';
import { previewKind } from '../../components/ArtifactsPanel/filePreviewModel';

const RECENT_ARTIFACT_WINDOW_MS = 60_000;

export interface AutoOpenArtifactOptions {
  sessionId: string | null | undefined;
  artifacts: readonly ArtifactItem[];
  isProcessing: boolean;
  shouldFullscreen: boolean;
  onAutoOpen: (artifactId: string) => void;
}

/**
 * Tracks seen artifact identities per session so switching to or restoring a
 * historical session never unexpectedly pops open the right-hand panel. Only
 * newly arriving previewable deliverables (during active processing or created
 * within the last 60s) trigger automatic opening.
 */
export function useAutoOpenArtifact({
  sessionId,
  artifacts,
  isProcessing,
  shouldFullscreen,
  onAutoOpen,
}: AutoOpenArtifactOptions): void {
  const seenBySessionRef = useRef<Map<string, Set<string>>>(new Map());
  const baselineReadyRef = useRef<Set<string>>(new Set());
  const onAutoOpenRef = useRef(onAutoOpen);
  onAutoOpenRef.current = onAutoOpen;

  useEffect(() => {
    const sid = (sessionId || '').trim();
    if (!sid || sid === 'new') return;

    let seen = seenBySessionRef.current.get(sid);
    if (!seen) {
      seen = new Set<string>();
      seenBySessionRef.current.set(sid, seen);
    }

    // First observation for this session establishes a silent baseline unless
    // the session is actively running and just produced a fresh deliverable.
    if (!baselineReadyRef.current.has(sid)) {
      baselineReadyRef.current.add(sid);
      if (!isProcessing) {
        for (const item of artifacts) {
          seen.add(item.id);
        }
        return;
      }
    }

    const now = Date.now();
    let newestCandidate: ArtifactItem | null = null;

    for (const item of artifacts) {
      if (seen.has(item.id)) continue;
      seen.add(item.id);

      const kind = previewKind({ name: item.name, mimeType: item.mimeType });
      if (kind === 'unsupported') continue;

      const ts = item.timestamp || 0;
      const isFresh = isProcessing || (ts > 0 && now - ts <= RECENT_ARTIFACT_WINDOW_MS);
      if (!isFresh) continue;

      if (!newestCandidate || (item.timestamp || 0) >= (newestCandidate.timestamp || 0)) {
        newestCandidate = item;
      }
    }

    if (newestCandidate && !shouldFullscreen) {
      onAutoOpenRef.current(newestCandidate.id);
    }
  }, [sessionId, artifacts, isProcessing, shouldFullscreen]);
}
