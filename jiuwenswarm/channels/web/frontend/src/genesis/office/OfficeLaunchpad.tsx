import { useCallback, useMemo, useState } from 'react';
import {
  ArrowUpRight,
  CalendarCheck2,
  FolderKanban,
  FolderOpen,
  NotebookPen,
  Paperclip,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { FileIcon } from '../../components/FileIcon';
import { selectProjectDirectory } from '../../features/workspace/projectDirectoryPicker';
import { toast } from '../../components/ui/Toast/toastStore';
import {
  FEATURED_OFFICE_EXAMPLES,
  OFFICE_SCENES,
  findFirstTemplateSlot,
  getOfficeSceneById,
  type OfficeExampleItem,
  type OfficeSceneDefinition,
  type OfficeSceneId,
} from './officeScenes';
import { fillOfficeComposerDraft } from './officeChatBridge';
import './OfficeLaunchpad.css';

export interface OfficeLaunchpadProps {
  selectedSceneId: OfficeSceneId | null;
  onSelectScene: (sceneId: OfficeSceneId | null) => void;
}

function CapsuleIcon({ scene }: { scene: OfficeSceneDefinition }) {
  if (scene.sampleFileName) {
    return (
      <span className="office-capsule__icon" aria-hidden="true">
        <FileIcon fileName={scene.sampleFileName} size={15} />
      </span>
    );
  }
  switch (scene.id) {
    case 'weekly-report':
      return (
        <span className="office-capsule__icon office-capsule__icon--glyph" aria-hidden="true">
          <CalendarCheck2 size={14} strokeWidth={2} />
        </span>
      );
    case 'meeting-minutes':
      return (
        <span className="office-capsule__icon office-capsule__icon--glyph" aria-hidden="true">
          <NotebookPen size={14} strokeWidth={2} />
        </span>
      );
    case 'batch-organize':
    default:
      return (
        <span className="office-capsule__icon office-capsule__icon--glyph" aria-hidden="true">
          <FolderKanban size={14} strokeWidth={2} />
        </span>
      );
  }
}

export function OfficeLaunchpad({ selectedSceneId, onSelectScene }: OfficeLaunchpadProps) {
  const { t } = useTranslation();
  const [pickingFolder, setPickingFolder] = useState(false);

  const activeScene = useMemo(() => getOfficeSceneById(selectedSceneId), [selectedSceneId]);
  const visibleExamples = useMemo(
    () => (activeScene ? activeScene.examples : FEATURED_OFFICE_EXAMPLES),
    [activeScene],
  );

  const handleToggleScene = useCallback(
    (sceneId: OfficeSceneId) => {
      onSelectScene(selectedSceneId === sceneId ? null : sceneId);
    },
    [selectedSceneId, onSelectScene],
  );

  const handleExampleClick = useCallback(
    async (example: OfficeExampleItem) => {
      onSelectScene(example.sceneId);
      const scene = getOfficeSceneById(example.sceneId);
      const skillName = scene?.capabilitySlug;

      if (example.action === 'pick_folder') {
        if (pickingFolder) return;
        setPickingFolder(true);
        try {
          const result = await selectProjectDirectory();
          if (!result.ok || !result.path) return;
          const prompt = t(example.promptKey, { folder: result.path });
          fillOfficeComposerDraft({
            text: prompt,
            replace: true,
            fromOfficeExample: true,
            sceneId: example.sceneId,
            skillName,
            selectRange: findFirstTemplateSlot(prompt),
          });
        } catch {
          toast.open({ content: t('officeLaunchpad.pickFolderFailed'), variant: 'error' });
        } finally {
          setPickingFolder(false);
        }
        return;
      }

      const prompt = t(example.promptKey);
      fillOfficeComposerDraft({
        text: prompt,
        replace: true,
        fromOfficeExample: true,
        sceneId: example.sceneId,
        skillName,
        selectRange: findFirstTemplateSlot(prompt),
        openAttachmentPicker: example.action === 'attach_file',
      });
    },
    [onSelectScene, pickingFolder, t],
  );

  return (
    <section
      className="office-launchpad"
      aria-label={t('officeLaunchpad.sectionLabel')}
      data-testid="office-launchpad"
    >
      <div
        className="office-capsules"
        role="tablist"
        aria-label={t('officeLaunchpad.sectionLabel')}
        data-testid="office-launchpad-capsules"
      >
        {OFFICE_SCENES.map(scene => {
          const isActive = selectedSceneId === scene.id;
          return (
            <button
              key={scene.id}
              type="button"
              role="tab"
              aria-selected={isActive}
              className={`office-capsule${isActive ? ' is-active' : ''}`}
              data-testid={`office-scene-capsule-${scene.id}`}
              onClick={() => handleToggleScene(scene.id)}
            >
              <CapsuleIcon scene={scene} />
              <span>{t(scene.titleKey)}</span>
            </button>
          );
        })}
      </div>

      <div className="office-examples" data-testid="office-launchpad-examples">
        {visibleExamples.map(example => {
          const isFile = example.action === 'attach_file';
          const isFolder = example.action === 'pick_folder';
          return (
            <button
              key={example.id}
              type="button"
              className={`office-example-row${isFile || isFolder ? ' office-example-row--action' : ''}`}
              data-testid={`office-example-${example.id}`}
              disabled={isFolder && pickingFolder}
              onClick={() => void handleExampleClick(example)}
            >
              {isFile ? (
                <Paperclip size={13} className="office-example-row__lead-icon" aria-hidden="true" />
              ) : isFolder ? (
                <FolderOpen size={13} className="office-example-row__lead-icon" aria-hidden="true" />
              ) : null}
              <span className="office-example-row__text">{t(example.labelKey)}</span>
              <ArrowUpRight size={14} className="office-example-row__arrow" aria-hidden="true" />
            </button>
          );
        })}
      </div>
    </section>
  );
}
