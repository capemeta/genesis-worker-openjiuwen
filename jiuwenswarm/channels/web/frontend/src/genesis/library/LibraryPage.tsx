import { useCallback, useEffect, useMemo, useRef, useState, type DragEvent } from 'react';
import {
  Check,
  Folder,
  FolderInput,
  MessageSquarePlus,
  RotateCcw,
  Send,
  Sparkles,
  Tag,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ColleagueArtifactsView } from './ColleagueArtifactsView';
import { ColleagueDispatchModal } from './ColleagueDispatchModal';
import { FileTypeBadge } from './FileTypeBadge';
import { LibraryBrowser } from './LibraryBrowser';
import { LibraryPreviewPane } from './LibraryPreviewPane';
import { LibrarySidebar } from './LibrarySidebar';
import { TaskArtifactsView } from './TaskArtifactsView';
import { getCategoryLabel, tLib } from './i18n';
import {
  archiveTaskArtifact,
  createLibraryFolder,
  createLibraryTextFile,
  fetchColleagueArtifacts,
  fetchLibraryList,
  fetchLibraryTree,
  fetchTaskArtifacts,
  moveLibraryEntries,
  prepareLibraryAttachments,
  purgeLibraryTrash,
  recordLibraryRecent,
  renameLibraryEntry,
  restoreLibraryTrash,
  setLibraryItemCategory,
  toggleLibraryFavorite,
  trashLibraryEntries,
  uploadLibraryFile,
  type ArtifactGroup,
  type CategoryCounts,
  type ChannelGroup,
  type ColleagueArtifactItem,
  type ColleagueGroup,
  type ColleagueSummary,
  type EditableLibraryCategory,
  type LibraryCategory,
  type LibraryFolderNode,
  type LibraryItem,
  type LibraryOrigin,
  type LibraryStats,
  type LibraryViewMode,
  type TrashItem,
} from './libraryApi';
import { dispatchLibraryToChat } from './libraryChatBridge';
import './library.css';

export type LibraryMode = 'personal' | 'digital_employee';

interface ToastState {
  id: number;
  message: string;
  undoTrashIds?: string[];
}

interface FolderDialogState {
  mode: 'move' | 'archive';
  paths?: string[];
  artifact?: LibraryItem;
}

interface NameDialogState {
  mode: 'folder' | 'markdown' | 'rename';
  parentPath?: string;
  targetPath?: string;
  initialValue: string;
}

interface DispatchDialogState {
  items?: LibraryItem[];
  folderPath?: string;
  instruction?: string;
}

const DEFAULT_STATS: LibraryStats = {
  total_files: 0,
  total_bytes: 0,
  favorites_count: 0,
  trash_count: 0,
};

const EDITABLE_CATEGORIES: EditableLibraryCategory[] = [
  'document',
  'sheet_slide',
  'media_web',
  'code',
  'other',
];

function flattenFolders(nodes: LibraryFolderNode[], depth = 0): Array<{ path: string; name: string; depth: number }> {
  const result: Array<{ path: string; name: string; depth: number }> = [];
  for (const node of nodes) {
    result.push({ path: node.path, name: node.name, depth });
    if (node.children.length > 0) {
      result.push(...flattenFolders(node.children, depth + 1));
    }
  }
  return result;
}

export function LibraryPage({
  isActive,
  mode = 'personal',
}: {
  isActive: boolean;
  mode?: LibraryMode;
}) {
  const { i18n } = useTranslation();
  const lang = i18n.language || 'zh';
  const isDigitalEmployeeMode = mode === 'digital_employee';

  const [view, setView] = useState<LibraryViewMode>('folder');
  const [artifactScope, setArtifactScope] = useState<'tasks' | 'colleagues'>(
    isDigitalEmployeeMode ? 'colleagues' : 'tasks',
  );
  const [currentFolder, setCurrentFolder] = useState('');
  const [folders, setFolders] = useState<LibraryFolderNode[]>([]);
  const [stats, setStats] = useState<LibraryStats>(DEFAULT_STATS);
  const [items, setItems] = useState<LibraryItem[]>([]);
  const [trashItems, setTrashItems] = useState<TrashItem[]>([]);

  // Task artifacts state (personal mode).
  const [artifactGroups, setArtifactGroups] = useState<ArtifactGroup[]>([]);
  const [artifactItems, setArtifactItems] = useState<LibraryItem[]>([]);
  const [taskArtifactsTotal, setTaskArtifactsTotal] = useState(0);
  const [taskIntermediateTotal, setTaskIntermediateTotal] = useState(0);
  const [includeIntermediate, setIncludeIntermediate] = useState(false);

  // Colleague artifacts state (digital employee mode).
  const [colleagues, setColleagues] = useState<ColleagueSummary[]>([]);
  const [colleagueGroups, setColleagueGroups] = useState<ColleagueGroup[]>([]);
  const [channelGroups, setChannelGroups] = useState<ChannelGroup[]>([]);
  const [colleagueItems, setColleagueItems] = useState<ColleagueArtifactItem[]>([]);
  const [colleagueArtifactsTotal, setColleagueArtifactsTotal] = useState(0);
  const [colleagueFilter, setColleagueFilter] = useState('');
  const [channelFilter, setChannelFilter] = useState('all');
  const [includeImports, setIncludeImports] = useState(false);

  const [loadingArtifacts, setLoadingArtifacts] = useState(false);

  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<LibraryCategory>('all');
  const [categoryCounts, setCategoryCounts] = useState<CategoryCounts | undefined>(undefined);
  const [originFilter, setOriginFilter] = useState<LibraryOrigin>('all');
  const [artifactFavoritesOnly, setArtifactFavoritesOnly] = useState(false);

  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(() => new Set());
  const [previewItem, setPreviewItem] = useState<LibraryItem | null>(null);
  const [categoryDialog, setCategoryDialog] = useState<LibraryItem | null>(null);
  const [nameDialog, setNameDialog] = useState<NameDialogState | null>(null);
  const [nameDraft, setNameDraft] = useState('');
  const [nameError, setNameError] = useState<string | null>(null);
  const [nameSubmitting, setNameSubmitting] = useState(false);
  const [folderDialog, setFolderDialog] = useState<FolderDialogState | null>(null);
  const [dialogTargetDir, setDialogTargetDir] = useState('');
  const [dispatchDialog, setDispatchDialog] = useState<DispatchDialogState | null>(null);
  const [toast, setToast] = useState<ToastState | null>(null);
  const [globalDragOver, setGlobalDragOver] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const nameInputRef = useRef<HTMLInputElement>(null);
  const uploadTargetRef = useRef<string>('');
  const dragDepthRef = useRef(0);
  const toastTimerRef = useRef<number | null>(null);

  useEffect(() => {
    setArtifactScope(isDigitalEmployeeMode ? 'colleagues' : 'tasks');
  }, [isDigitalEmployeeMode]);

  const openNameDialog = useCallback((dialog: NameDialogState) => {
    setNameDialog(dialog);
    setNameDraft(dialog.initialValue);
    setNameError(null);
    setNameSubmitting(false);
    setTimeout(() => {
      nameInputRef.current?.focus();
      if (dialog.initialValue) {
        nameInputRef.current?.select();
      }
    }, 0);
  }, []);

  const showToast = useCallback((message: string, undoTrashIds?: string[]) => {
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    setToast({ id: Date.now(), message, undoTrashIds });
    toastTimerRef.current = window.setTimeout(() => {
      setToast(null);
    }, undoTrashIds ? 5500 : 3000);
  }, []);

  const refreshTree = useCallback(async () => {
    try {
      const res = await fetchLibraryTree();
      setFolders(res.folders);
      setStats(res.stats);
    } catch {
      // Keep existing tree state on transient error.
    }
  }, []);

  const refreshCurrentList = useCallback(async () => {
    if (view === 'artifacts') {
      setLoadingArtifacts(true);
      try {
        if (artifactScope === 'colleagues') {
          const res = await fetchColleagueArtifacts({
            colleagueId: colleagueFilter,
            channel: channelFilter,
            flow: includeImports ? 'all' : 'output',
            category,
            q: query,
            favoritesOnly: artifactFavoritesOnly,
          });
          setColleagues(res.colleagues);
          setColleagueGroups(res.by_colleague);
          setChannelGroups(res.by_channel);
          setColleagueItems(res.items);
          setColleagueArtifactsTotal(res.total_count);
          setCategoryCounts(res.category_counts);
        } else {
          const res = await fetchTaskArtifacts({
            q: query,
            category,
            favoritesOnly: artifactFavoritesOnly,
            includeIntermediate,
          });
          setArtifactGroups(res.groups);
          setArtifactItems(res.items);
          setTaskArtifactsTotal(res.deliverable_count ?? res.total_count);
          setTaskIntermediateTotal(res.intermediate_count ?? 0);
          setCategoryCounts(res.category_counts);
        }
      } catch {
        setCategoryCounts(undefined);
        if (artifactScope === 'colleagues') {
          setColleagueGroups([]);
          setChannelGroups([]);
          setColleagueItems([]);
        } else {
          setArtifactGroups([]);
          setArtifactItems([]);
        }
      } finally {
        setLoadingArtifacts(false);
      }
      return;
    }

    try {
      const res = await fetchLibraryList({
        view,
        path: view === 'folder' ? currentFolder : '',
        q: query,
        category,
        origin: view === 'recent' || view === 'favorites' ? originFilter : 'all',
      });
      if (view === 'trash') {
        setTrashItems(res.items as TrashItem[]);
        setCategoryCounts(undefined);
      } else {
        setItems(res.items as LibraryItem[]);
        setCategoryCounts(res.category_counts);
      }
    } catch {
      setItems([]);
      setTrashItems([]);
      setCategoryCounts(undefined);
    }
  }, [
    view,
    artifactScope,
    colleagueFilter,
    channelFilter,
    includeImports,
    includeIntermediate,
    currentFolder,
    query,
    category,
    originFilter,
    artifactFavoritesOnly,
  ]);

  const refreshAll = useCallback(async () => {
    await Promise.all([refreshTree(), refreshCurrentList()]);
  }, [refreshTree, refreshCurrentList]);

  useEffect(() => {
    if (!isActive) return;
    void refreshTree();
    void fetchTaskArtifacts({})
      .then((res) => {
        setTaskArtifactsTotal(res.deliverable_count ?? res.total_count);
        setTaskIntermediateTotal(res.intermediate_count ?? 0);
      })
      .catch(() => {});
    void fetchColleagueArtifacts({ flow: 'output' })
      .then((res) => setColleagueArtifactsTotal(res.total_count))
      .catch(() => {});
  }, [isActive, refreshTree]);

  useEffect(() => {
    if (!isActive) return;
    void refreshCurrentList();
  }, [isActive, refreshCurrentList]);

  const handleSelectView = useCallback((nextView: LibraryViewMode, folderPath?: string) => {
    setView(nextView);
    if (nextView === 'folder' && folderPath !== undefined) {
      setCurrentFolder(folderPath);
    }
    setPreviewItem(null);
    setSelectedKeys(new Set());
    setQuery('');
    setCategory('all');
    setOriginFilter('all');
  }, []);

  const allTaskArtifactItems = useMemo(() => {
    const byKey = new Map<string, LibraryItem>();
    for (const item of artifactItems) {
      byKey.set(item.key, item);
    }
    for (const group of artifactGroups) {
      for (const item of group.items) {
        if (!byKey.has(item.key)) byKey.set(item.key, item);
      }
      for (const item of group.intermediate_items ?? []) {
        if (!byKey.has(item.key)) byKey.set(item.key, item);
      }
    }
    return Array.from(byKey.values());
  }, [artifactGroups, artifactItems]);

  const activeItemsList: LibraryItem[] =
    view === 'artifacts'
      ? artifactScope === 'colleagues'
        ? colleagueItems
        : allTaskArtifactItems
      : items;

  // Keep open preview item synchronized with latest server metadata (e.g. category reset/change).
  useEffect(() => {
    if (!previewItem) return;
    const latest = activeItemsList.find((i) => i.key === previewItem.key);
    if (
      latest &&
      (latest.category !== previewItem.category ||
        latest.category_custom !== previewItem.category_custom ||
        latest.is_favorite !== previewItem.is_favorite)
    ) {
      setPreviewItem(latest);
    }
  }, [activeItemsList, previewItem]);

  const selectedItems = useMemo(
    () => activeItemsList.filter((item) => selectedKeys.has(item.key)),
    [activeItemsList, selectedKeys],
  );
  const selectedFilesOnly = useMemo(() => selectedItems.filter((i) => !i.is_dir), [selectedItems]);
  const selectedLibraryPaths = useMemo(
    () => selectedItems.filter((i) => i.source === 'library').map((i) => i.path),
    [selectedItems],
  );

  const handleToggleSelect = useCallback((item: LibraryItem) => {
    setSelectedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(item.key)) next.delete(item.key);
      else next.add(item.key);
      return next;
    });
  }, []);

  const handleOpenItem = useCallback((item: LibraryItem) => {
    if (item.is_dir) {
      setView('folder');
      setCurrentFolder(item.path);
      setPreviewItem(null);
      setSelectedKeys(new Set());
      return;
    }
    setPreviewItem(item);
    void recordLibraryRecent({
      key: item.key,
      source: item.source,
      path: item.path,
      name: item.name,
      session_id: item.source_session_id,
      session_title: item.source_session_title,
    }).catch(() => {});
  }, []);

  const handleSubmitNameDialog = useCallback(async () => {
    if (!nameDialog || nameSubmitting) return;
    const trimmed = nameDraft.trim();
    if (!trimmed) return;
    setNameSubmitting(true);
    setNameError(null);
    try {
      if (nameDialog.mode === 'folder') {
        const parent = nameDialog.parentPath ?? currentFolder;
        await createLibraryFolder(parent, trimmed);
      } else if (nameDialog.mode === 'markdown') {
        const parent = nameDialog.parentPath ?? currentFolder;
        const res = await createLibraryTextFile(parent, trimmed, `# ${trimmed.replace(/\.md$/i, '')}\n\n`);
        setPreviewItem(res.item);
      } else if (nameDialog.mode === 'rename' && nameDialog.targetPath) {
        await renameLibraryEntry(nameDialog.targetPath, trimmed);
      }
      setNameDialog(null);
      await refreshAll();
    } catch (err) {
      setNameError(err instanceof Error ? err.message : 'Operation failed');
    } finally {
      setNameSubmitting(false);
    }
  }, [currentFolder, nameDialog, nameDraft, nameSubmitting, refreshAll]);

  const handleUploadFiles = useCallback(
    async (fileList: FileList | File[], targetDir: string) => {
      const files = Array.from(fileList);
      if (files.length === 0) return;
      const activeCat = view === 'folder' && category !== 'all' ? category : undefined;
      let uploaded = 0;
      for (const file of files) {
        try {
          await uploadLibraryFile(targetDir, file, activeCat);
          uploaded += 1;
        } catch (err) {
          showToast(err instanceof Error ? err.message : `Upload failed: ${file.name}`);
        }
      }
      if (uploaded > 0) {
        if (activeCat) {
          showToast(
            tLib('uploadedWithCategoryToast', lang, {
              count: uploaded,
              category: getCategoryLabel(activeCat, lang),
            }),
          );
        } else {
          showToast(tLib('uploadedToast', lang, { count: uploaded }));
        }
        await refreshAll();
      }
    },
    [category, lang, refreshAll, showToast, view],
  );

  const handleChangeItemCategory = useCallback(
    async (item: LibraryItem, nextCategory: EditableLibraryCategory | null) => {
      try {
        await setLibraryItemCategory(item.key, nextCategory);
        setCategoryDialog(null);
        if (previewItem && previewItem.key === item.key) {
          setPreviewItem((prev) =>
            prev
              ? {
                  ...prev,
                  ...(nextCategory ? { category: nextCategory } : {}),
                  category_custom: nextCategory !== null,
                }
              : prev,
          );
        }
        if (nextCategory) {
          showToast(
            tLib('categoryUpdatedToast', lang, {
              category: getCategoryLabel(nextCategory, lang),
            }),
          );
        } else {
          showToast(tLib('categoryResetToast', lang));
        }
        await refreshAll();
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Failed to update category');
      }
    },
    [lang, previewItem, refreshAll, showToast],
  );

  const handleTriggerUpload = useCallback((targetFolder: string) => {
    uploadTargetRef.current = targetFolder;
    fileInputRef.current?.click();
  }, []);

  const handleMoveToTrash = useCallback(
    async (paths: string[]) => {
      if (paths.length === 0) return;
      try {
        const res = await trashLibraryEntries(paths);
        const ids = res.trashed.map((t) => t.trash_id);
        setSelectedKeys(new Set());
        if (previewItem && previewItem.source === 'library' && paths.includes(previewItem.path)) {
          setPreviewItem(null);
        }
        if (view === 'folder' && paths.includes(currentFolder)) {
          const parent = currentFolder.includes('/') ? currentFolder.slice(0, currentFolder.lastIndexOf('/')) : '';
          setCurrentFolder(parent);
        }
        showToast(tLib('movedToTrashToast', lang, { count: ids.length }), ids);
        await refreshAll();
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Delete failed');
      }
    },
    [currentFolder, lang, previewItem, refreshAll, showToast, view],
  );

  const handleRestoreTrash = useCallback(
    async (trashIds: string[]) => {
      if (trashIds.length === 0) return;
      try {
        const res = await restoreLibraryTrash(trashIds);
        setToast(null);
        showToast(tLib('restoredToast', lang, { count: res.items.length }));
        await refreshAll();
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Restore failed');
      }
    },
    [lang, refreshAll, showToast],
  );

  const handlePurgeTrash = useCallback(
    async (trashId?: string) => {
      try {
        await purgeLibraryTrash(trashId);
        await refreshAll();
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Purge failed');
      }
    },
    [refreshAll, showToast],
  );

  const handleToggleFavorite = useCallback(
    async (item: LibraryItem) => {
      try {
        const nextFav = !item.is_favorite;
        await toggleLibraryFavorite({
          key: item.key,
          favorite: nextFav,
          source: item.source,
          path: item.path,
          name: item.name,
          session_id: item.source_session_id,
          session_title: item.source_session_title,
        });
        if (previewItem && previewItem.key === item.key) {
          setPreviewItem({ ...previewItem, is_favorite: nextFav });
        }
        await refreshAll();
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Favorite failed');
      }
    },
    [previewItem, refreshAll, showToast],
  );

  const handleDropEntriesToFolder = useCallback(
    async (paths: string[], targetFolder: string) => {
      try {
        await moveLibraryEntries(paths, targetFolder);
        setSelectedKeys(new Set());
        await refreshAll();
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Move failed');
      }
    },
    [refreshAll, showToast],
  );

  const handleAddToChat = useCallback(
    async (targetItems: LibraryItem[], targetMode: 'current' | 'new', promptPrefix?: string) => {
      const files = targetItems.filter((i) => !i.is_dir);
      if (files.length === 0) return;
      if (isDigitalEmployeeMode) {
        setDispatchDialog({ items: files, instruction: promptPrefix });
        return;
      }
      try {
        const res = await prepareLibraryAttachments({
          items: files.map((item) => ({
            source: item.source,
            path: item.path,
            session_id: item.source_session_id,
            session_title: item.source_session_title,
          })),
        });
        setSelectedKeys(new Set());
        dispatchLibraryToChat({
          mode: targetMode,
          picks: res.picks,
          initialPrompt: promptPrefix,
        });
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Failed to attach files');
      }
    },
    [isDigitalEmployeeMode, showToast],
  );

  const handleChatWithFolder = useCallback(
    async (folderPath: string) => {
      if (isDigitalEmployeeMode) {
        setDispatchDialog({ folderPath });
        return;
      }
      try {
        const res = await prepareLibraryAttachments({ folder_path: folderPath });
        dispatchLibraryToChat({
          mode: 'new',
          picks: res.picks,
          initialPrompt: res.context_text || undefined,
        });
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Failed to prepare folder context');
      }
    },
    [isDigitalEmployeeMode, showToast],
  );

  const handleConfirmFolderDialog = useCallback(async () => {
    if (!folderDialog) return;
    try {
      if (folderDialog.mode === 'move' && folderDialog.paths) {
        await moveLibraryEntries(folderDialog.paths, dialogTargetDir);
        setSelectedKeys(new Set());
      } else if (folderDialog.mode === 'archive' && folderDialog.artifact) {
        const res = await archiveTaskArtifact({
          sourcePath: folderDialog.artifact.path,
          targetDir: dialogTargetDir,
          sessionId: folderDialog.artifact.source_session_id,
          sessionTitle: folderDialog.artifact.source_session_title,
        });
        showToast(tLib('archivedToast', lang, { path: res.item.path }));
        if (previewItem && previewItem.key === folderDialog.artifact.key) {
          setPreviewItem({ ...previewItem, archived_rel_path: res.item.path });
        }
      }
      setFolderDialog(null);
      await refreshAll();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Operation failed');
    }
  }, [dialogTargetDir, folderDialog, lang, previewItem, refreshAll, showToast]);

  const handleJumpToArchived = useCallback(async (relPath: string) => {
    const parent = relPath.includes('/') ? relPath.slice(0, relPath.lastIndexOf('/')) : '';
    setView('folder');
    setCurrentFolder(parent);
    setSelectedKeys(new Set());
    try {
      const res = await fetchLibraryList({ view: 'folder', path: parent });
      const list = res.items as LibraryItem[];
      setItems(list);
      const match = list.find((i) => i.path === relPath);
      if (match) setPreviewItem(match);
    } catch {
      // Fallback to folder view.
    }
  }, []);

  const handleGlobalDragEnter = (e: DragEvent) => {
    if (!e.dataTransfer.types.includes('Files')) return;
    e.preventDefault();
    dragDepthRef.current += 1;
    setGlobalDragOver(true);
  };

  const handleGlobalDragOver = (e: DragEvent) => {
    if (!e.dataTransfer.types.includes('Files')) return;
    e.preventDefault();
  };

  const handleGlobalDragLeave = (e: DragEvent) => {
    if (!e.dataTransfer.types.includes('Files')) return;
    e.preventDefault();
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) setGlobalDragOver(false);
  };

  const handleGlobalDrop = (e: DragEvent) => {
    if (!e.dataTransfer.files || e.dataTransfer.files.length === 0) return;
    e.preventDefault();
    dragDepthRef.current = 0;
    setGlobalDragOver(false);
    const targetDir = view === 'folder' ? currentFolder : '';
    void handleUploadFiles(e.dataTransfer.files, targetDir);
  };

  const flatFolders = useMemo(() => flattenFolders(folders), [folders]);

  const showScopeSwitch = taskArtifactsTotal > 0 || colleagueArtifactsTotal > 0;
  const artifactScopeSwitch = showScopeSwitch ? (
    <div className="gl-segmented gl-scope-switch">
      <button
        type="button"
        className={`gl-segmented-btn${artifactScope === 'tasks' ? ' is-active' : ''}`}
        onClick={() => {
          setArtifactScope('tasks');
          setSelectedKeys(new Set());
        }}
      >
        <span>{tLib('taskArtifacts', lang)}</span>
      </button>
      <button
        type="button"
        className={`gl-segmented-btn${artifactScope === 'colleagues' ? ' is-active' : ''}`}
        onClick={() => {
          setArtifactScope('colleagues');
          setSelectedKeys(new Set());
        }}
      >
        <span>{tLib('colleagueArtifacts', lang)}</span>
      </button>
    </div>
  ) : null;

  const sidebarArtifactsCount = isDigitalEmployeeMode ? colleagueArtifactsTotal : taskArtifactsTotal;

  return (
    <div
      className="gl-root"
      onDragEnter={handleGlobalDragEnter}
      onDragOver={handleGlobalDragOver}
      onDragLeave={handleGlobalDragLeave}
      onDrop={handleGlobalDrop}
    >
      <input
        ref={fileInputRef}
        type="file"
        multiple
        className="gl-hidden-input"
        onChange={(e) => {
          if (e.target.files && e.target.files.length > 0) {
            void handleUploadFiles(e.target.files, uploadTargetRef.current);
          }
          e.target.value = '';
        }}
      />

      {previewItem ? (
        <LibraryPreviewPane
          lang={lang}
          item={previewItem}
          siblings={activeItemsList}
          onClose={() => setPreviewItem(null)}
          onSelectSibling={(nextItem) => handleOpenItem(nextItem)}
          onToggleFavorite={(item) => void handleToggleFavorite(item)}
          onAddToChat={(list, targetMode, prompt) => void handleAddToChat(list, targetMode, prompt)}
          onArchiveArtifact={
            previewItem.source === 'artifact'
              ? (item) => {
                  setDialogTargetDir(currentFolder);
                  setFolderDialog({ mode: 'archive', artifact: item });
                }
              : undefined
          }
          onContentSaved={(updated) => {
            setPreviewItem(updated);
            void refreshAll();
          }}
          onChangeCategory={(item, nextCat) => void handleChangeItemCategory(item, nextCat)}
        />
      ) : (
        <>
          <LibrarySidebar
            lang={lang}
            isDigitalEmployeeMode={isDigitalEmployeeMode}
            view={view}
            currentFolder={currentFolder}
            folders={folders}
            stats={stats}
            artifactsCount={sidebarArtifactsCount}
            onSelectView={handleSelectView}
            onStartCreateFolder={(parent) => {
              setCurrentFolder(parent);
              setView('folder');
              openNameDialog({ mode: 'folder', parentPath: parent, initialValue: '' });
            }}
            onStartCreateMarkdown={(parent) => {
              setCurrentFolder(parent);
              setView('folder');
              openNameDialog({ mode: 'markdown', parentPath: parent, initialValue: '' });
            }}
            onTriggerUpload={handleTriggerUpload}
            onChatWithFolder={(fp) => void handleChatWithFolder(fp)}
            onRenameFolder={(fp, currentName) => {
              openNameDialog({ mode: 'rename', targetPath: fp, initialValue: currentName });
            }}
            onTrashFolder={(fp) => void handleMoveToTrash([fp])}
            onDropEntriesToFolder={(paths, target) => void handleDropEntriesToFolder(paths, target)}
            onDropLocalFilesToFolder={(files, target) => void handleUploadFiles(files, target)}
          />

          <main className="gl-main">
            {view === 'artifacts' ? (
              artifactScope === 'colleagues' ? (
                <ColleagueArtifactsView
                  lang={lang}
                  isDigitalEmployeeMode={isDigitalEmployeeMode}
                  colleagues={colleagues}
                  byColleague={colleagueGroups}
                  byChannel={channelGroups}
                  items={colleagueItems}
                  loading={loadingArtifacts}
                  query={query}
                  colleagueFilter={colleagueFilter}
                  channelFilter={channelFilter}
                  category={category}
                  categoryCounts={categoryCounts}
                  includeImports={includeImports}
                  favoritesOnly={artifactFavoritesOnly}
                  selectedKeys={selectedKeys}
                  headerSwitch={artifactScopeSwitch}
                  onQueryChange={setQuery}
                  onColleagueFilterChange={setColleagueFilter}
                  onChannelFilterChange={setChannelFilter}
                  onCategoryChange={setCategory}
                  onIncludeImportsChange={setIncludeImports}
                  onFavoritesOnlyChange={setArtifactFavoritesOnly}
                  onRefresh={() => void refreshCurrentList()}
                  onToggleSelect={handleToggleSelect}
                  onOpenPreview={handleOpenItem}
                  onPrimaryAction={(list) => void handleAddToChat(list, 'current')}
                  onArchiveArtifact={(item) => {
                    setDialogTargetDir(currentFolder);
                    setFolderDialog({ mode: 'archive', artifact: item });
                  }}
                  onJumpToArchived={(rel) => void handleJumpToArchived(rel)}
                  onToggleFavorite={(item) => void handleToggleFavorite(item)}
                  onRequestChangeCategory={(item) => setCategoryDialog(item)}
                />
              ) : (
                <TaskArtifactsView
                  lang={lang}
                  groups={artifactGroups}
                  items={artifactItems}
                  loading={loadingArtifacts}
                  query={query}
                  category={category}
                  categoryCounts={categoryCounts}
                  includeIntermediate={includeIntermediate}
                  intermediateTotal={taskIntermediateTotal}
                  favoritesOnly={artifactFavoritesOnly}
                  selectedKeys={selectedKeys}
                  headerSwitch={artifactScopeSwitch}
                  onQueryChange={setQuery}
                  onCategoryChange={setCategory}
                  onIncludeIntermediateChange={setIncludeIntermediate}
                  onFavoritesOnlyChange={setArtifactFavoritesOnly}
                  onRefresh={() => void refreshCurrentList()}
                  onToggleSelect={handleToggleSelect}
                  onOpenPreview={handleOpenItem}
                  onAddToChat={(list, targetMode) => void handleAddToChat(list, targetMode)}
                  onArchiveArtifact={(item) => {
                    setDialogTargetDir(currentFolder);
                    setFolderDialog({ mode: 'archive', artifact: item });
                  }}
                  onJumpToArchived={(rel) => void handleJumpToArchived(rel)}
                  onToggleFavorite={(item) => void handleToggleFavorite(item)}
                  onRequestChangeCategory={(item) => setCategoryDialog(item)}
                />
              )
            ) : (
              <LibraryBrowser
                lang={lang}
                view={view}
                currentFolder={currentFolder}
                items={items}
                trashItems={trashItems}
                query={query}
                category={category}
                categoryCounts={categoryCounts}
                originFilter={originFilter}
                selectedKeys={selectedKeys}
                onQueryChange={setQuery}
                onCategoryChange={setCategory}
                onOriginFilterChange={setOriginFilter}
                onNavigateFolder={(fp) => {
                  setCurrentFolder(fp);
                  setSelectedKeys(new Set());
                }}
                onToggleSelect={handleToggleSelect}
                onOpenItem={handleOpenItem}
                onTriggerUpload={handleTriggerUpload}
                onStartRename={(p, currentName) =>
                  openNameDialog({ mode: 'rename', targetPath: p, initialValue: currentName })
                }
                onRequestChangeCategory={(item) => setCategoryDialog(item)}
                onAddToChat={(list, targetMode) => void handleAddToChat(list, targetMode)}
                onChatWithFolder={(fp) => void handleChatWithFolder(fp)}
                onToggleFavorite={(item) => void handleToggleFavorite(item)}
                onRequestMove={(paths) => {
                  setDialogTargetDir('');
                  setFolderDialog({ mode: 'move', paths });
                }}
                onMoveToTrash={(paths) => void handleMoveToTrash(paths)}
                onRestoreTrash={(ids) => void handleRestoreTrash(ids)}
                onPurgeTrash={(id) => void handlePurgeTrash(id)}
                onDropEntriesToFolder={(paths, target) => void handleDropEntriesToFolder(paths, target)}
              />
            )}

            {selectedItems.length > 0 && view !== 'trash' && (
              <div className="gl-floating-dock">
                <span className="gl-dock-count">
                  {tLib('selectedCount', lang, { count: selectedItems.length })}
                </span>
                <div className="gl-dock-sep" />
                {selectedFilesOnly.length > 0 && (
                  isDigitalEmployeeMode ? (
                    <button
                      type="button"
                      className="gl-dock-btn gl-dock-btn--primary"
                      onClick={() => setDispatchDialog({ items: selectedFilesOnly })}
                    >
                      <Send size={13} />
                      <span>{tLib('dispatchToEmployee', lang)}</span>
                    </button>
                  ) : (
                    <>
                      <button
                        type="button"
                        className="gl-dock-btn gl-dock-btn--primary"
                        onClick={() => void handleAddToChat(selectedFilesOnly, 'current')}
                      >
                        <MessageSquarePlus size={14} />
                        <span>{tLib('addToCurrentChat', lang)}</span>
                      </button>
                      <button
                        type="button"
                        className="gl-dock-btn"
                        onClick={() => void handleAddToChat(selectedFilesOnly, 'new')}
                      >
                        <Sparkles size={14} />
                        <span>{tLib('newTaskWithFiles', lang)}</span>
                      </button>
                    </>
                  )
                )}
                {selectedLibraryPaths.length > 0 && (
                  <>
                    <button
                      type="button"
                      className="gl-dock-btn"
                      onClick={() => {
                        setDialogTargetDir('');
                        setFolderDialog({ mode: 'move', paths: selectedLibraryPaths });
                      }}
                    >
                      <FolderInput size={14} />
                      <span>{tLib('moveTo', lang)}</span>
                    </button>
                    <button
                      type="button"
                      className="gl-dock-btn gl-dock-btn--danger"
                      onClick={() => void handleMoveToTrash(selectedLibraryPaths)}
                    >
                      <Trash2 size={14} />
                      <span>{tLib('delete', lang)}</span>
                    </button>
                  </>
                )}
                <button
                  type="button"
                  className="gl-dock-close"
                  onClick={() => setSelectedKeys(new Set())}
                  aria-label="Clear selection"
                >
                  <X size={14} />
                </button>
              </div>
            )}
          </main>
        </>
      )}

      {globalDragOver && (
        <div className="gl-drop-overlay">
          <div className="gl-drop-card">
            <Upload size={28} />
            <span>
              {tLib('dropToUpload', lang, {
                folder: view === 'folder' && currentFolder ? currentFolder : tLib('myFiles', lang),
              })}
            </span>
          </div>
        </div>
      )}

      {nameDialog && (
        <div className="gl-modal-backdrop" onClick={() => setNameDialog(null)}>
          <div className="gl-modal gl-name-modal" onClick={(e) => e.stopPropagation()}>
            <header className="gl-modal-header">
              <div className="gl-modal-title-with-icon">
                <FileTypeBadge
                  fileType={nameDialog.mode === 'folder' ? 'folder' : 'markdown'}
                  isDir={nameDialog.mode === 'folder'}
                  size="sm"
                />
                <h3 className="gl-modal-title">
                  {nameDialog.mode === 'folder'
                    ? tLib('newFolder', lang)
                    : nameDialog.mode === 'markdown'
                      ? tLib('newMarkdown', lang)
                      : tLib('rename', lang)}
                </h3>
              </div>
              <button type="button" className="gl-icon-btn" onClick={() => setNameDialog(null)}>
                <X size={16} />
              </button>
            </header>
            <div className="gl-name-modal-body">
              {nameDialog.mode !== 'rename' && (
                <div className="gl-name-modal-location">
                  <span>{tLib('locationLabel', lang)}:</span>
                  <strong>
                    {nameDialog.parentPath
                      ? `${tLib('myFiles', lang)} / ${nameDialog.parentPath}`
                      : tLib('rootFolderName', lang)}
                  </strong>
                </div>
              )}
              <input
                ref={nameInputRef}
                className="gl-modal-input"
                value={nameDraft}
                placeholder={
                  nameDialog.mode === 'folder'
                    ? tLib('folderNamePlaceholder', lang)
                    : tLib('markdownNamePlaceholder', lang)
                }
                onChange={(e) => {
                  setNameDraft(e.target.value);
                  if (nameError) setNameError(null);
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && nameDraft.trim()) {
                    void handleSubmitNameDialog();
                  } else if (e.key === 'Escape') {
                    setNameDialog(null);
                  }
                }}
              />
              {nameError && <div className="gl-modal-error">{nameError}</div>}
            </div>
            <footer className="gl-modal-footer">
              <button type="button" className="gl-secondary-btn" onClick={() => setNameDialog(null)}>
                {tLib('cancel', lang)}
              </button>
              <button
                type="button"
                className="gl-primary-btn"
                disabled={!nameDraft.trim() || nameSubmitting}
                onClick={() => void handleSubmitNameDialog()}
              >
                {nameDialog.mode === 'rename' ? tLib('saveChanges', lang) : tLib('createButton', lang)}
              </button>
            </footer>
          </div>
        </div>
      )}

      {folderDialog && (
        <div className="gl-modal-backdrop" onClick={() => setFolderDialog(null)}>
          <div className="gl-modal gl-folder-modal" onClick={(e) => e.stopPropagation()}>
            <header className="gl-modal-header">
              <h3 className="gl-modal-title">
                {folderDialog.mode === 'archive'
                  ? tLib('archiveModalTitle', lang)
                  : tLib('selectFolderTitle', lang)}
              </h3>
              <button type="button" className="gl-icon-btn" onClick={() => setFolderDialog(null)}>
                <X size={16} />
              </button>
            </header>
            <div className="gl-folder-picker-list">
              <button
                type="button"
                className={`gl-folder-picker-item${dialogTargetDir === '' ? ' is-active' : ''}`}
                onClick={() => setDialogTargetDir('')}
              >
                <Folder size={15} />
                <span>{tLib('rootFolderName', lang)}</span>
              </button>
              {flatFolders.map((f) => (
                <button
                  key={f.path}
                  type="button"
                  className={`gl-folder-picker-item${dialogTargetDir === f.path ? ' is-active' : ''}`}
                  style={{ paddingLeft: `${16 + (f.depth + 1) * 16}px` }}
                  onClick={() => setDialogTargetDir(f.path)}
                >
                  <Folder size={15} />
                  <span>{f.name}</span>
                </button>
              ))}
            </div>
            <footer className="gl-modal-footer">
              <button type="button" className="gl-secondary-btn" onClick={() => setFolderDialog(null)}>
                {tLib('cancel', lang)}
              </button>
              <button type="button" className="gl-primary-btn" onClick={() => void handleConfirmFolderDialog()}>
                {tLib('confirm', lang)}
              </button>
            </footer>
          </div>
        </div>
      )}

      {categoryDialog && (
        <div className="gl-modal-backdrop" onClick={() => setCategoryDialog(null)}>
          <div className="gl-modal gl-category-modal" onClick={(e) => e.stopPropagation()}>
            <header className="gl-modal-header">
              <div className="gl-modal-title-with-icon">
                <Tag size={16} className="gl-header-accent-icon" />
                <h3 className="gl-modal-title">{tLib('categoryModalTitle', lang)}</h3>
              </div>
              <button type="button" className="gl-icon-btn" onClick={() => setCategoryDialog(null)}>
                <X size={16} />
              </button>
            </header>
            <div className="gl-category-modal-body">
              <div className="gl-category-modal-file" title={categoryDialog.name}>
                <FileTypeBadge fileType={categoryDialog.file_type} size="sm" />
                <span>{categoryDialog.name}</span>
              </div>
              <div className="gl-category-options">
                {EDITABLE_CATEGORIES.map((cat) => {
                  const isActive = categoryDialog.category === cat;
                  return (
                    <button
                      key={cat}
                      type="button"
                      className={`gl-category-option${isActive ? ' is-active' : ''}`}
                      onClick={() => void handleChangeItemCategory(categoryDialog, cat)}
                    >
                      <span>{getCategoryLabel(cat, lang)}</span>
                      {isActive && <Check size={15} />}
                    </button>
                  );
                })}
              </div>
            </div>
            {categoryDialog.category_custom && (
              <footer className="gl-modal-footer gl-category-modal-footer">
                <button
                  type="button"
                  className="gl-secondary-btn"
                  onClick={() => void handleChangeItemCategory(categoryDialog, null)}
                >
                  <RotateCcw size={13} />
                  <span>{tLib('resetAutoCategory', lang)}</span>
                </button>
              </footer>
            )}
          </div>
        </div>
      )}

      <ColleagueDispatchModal
        open={dispatchDialog !== null}
        lang={lang}
        items={dispatchDialog?.items}
        folderPath={dispatchDialog?.folderPath}
        initialInstruction={dispatchDialog?.instruction}
        onClose={() => setDispatchDialog(null)}
        onDispatched={() => setSelectedKeys(new Set())}
      />

      {toast && (
        <div className="gl-toast">
          <span>{toast.message}</span>
          {toast.undoTrashIds && toast.undoTrashIds.length > 0 && (
            <button
              type="button"
              className="gl-toast-undo"
              onClick={() => void handleRestoreTrash(toast.undoTrashIds!)}
            >
              <RotateCcw size={13} />
              <span>{tLib('undo', lang)}</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}
