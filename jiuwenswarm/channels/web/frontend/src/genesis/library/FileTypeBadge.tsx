import {
  File,
  FileCode2,
  FileImage,
  FileSpreadsheet,
  FileText,
  FileVideo,
  Folder,
  Globe,
  Music,
  Presentation,
} from 'lucide-react';
import { buildRawFileUrl, type LibrarySource } from './libraryApi';

interface FileTypeBadgeProps {
  fileType: string;
  isDir?: boolean;
  size?: 'sm' | 'md' | 'lg';
  source?: LibrarySource;
  path?: string;
  showThumbnail?: boolean;
  name?: string;
}

const BADGE_CLASS: Record<string, string> = {
  folder: 'gl-badge--folder',
  markdown: 'gl-badge--doc',
  text: 'gl-badge--doc',
  docx: 'gl-badge--doc',
  document: 'gl-badge--doc',
  spreadsheet: 'gl-badge--sheet',
  presentation: 'gl-badge--slide',
  pdf: 'gl-badge--pdf',
  html: 'gl-badge--web',
  image: 'gl-badge--media',
  video: 'gl-badge--media',
  audio: 'gl-badge--media',
  code: 'gl-badge--code',
  other: 'gl-badge--other',
};

export function FileTypeBadge({
  fileType,
  isDir,
  size = 'md',
  source,
  path,
  showThumbnail = false,
  name,
}: FileTypeBadgeProps) {
  const iconSize = size === 'sm' ? 15 : size === 'lg' ? 22 : 17;

  if (!isDir && showThumbnail && fileType === 'image' && source && path) {
    return (
      <span className={`gl-badge gl-badge--${size} gl-badge--thumb`}>
        <img src={buildRawFileUrl(source, path)} alt={name || ''} loading="lazy" />
      </span>
    );
  }

  const key = isDir ? 'folder' : fileType || 'other';
  const variant = BADGE_CLASS[key] || 'gl-badge--other';

  const renderIcon = () => {
    if (isDir) return <Folder size={iconSize} strokeWidth={1.85} fill="currentColor" fillOpacity={0.18} />;
    switch (fileType) {
      case 'markdown':
      case 'text':
      case 'docx':
      case 'document':
      case 'pdf':
        return <FileText size={iconSize} strokeWidth={1.8} />;
      case 'spreadsheet':
        return <FileSpreadsheet size={iconSize} strokeWidth={1.8} />;
      case 'presentation':
        return <Presentation size={iconSize} strokeWidth={1.8} />;
      case 'html':
        return <Globe size={iconSize} strokeWidth={1.8} />;
      case 'image':
        return <FileImage size={iconSize} strokeWidth={1.8} />;
      case 'video':
        return <FileVideo size={iconSize} strokeWidth={1.8} />;
      case 'audio':
        return <Music size={iconSize} strokeWidth={1.8} />;
      case 'code':
        return <FileCode2 size={iconSize} strokeWidth={1.8} />;
      default:
        return <File size={iconSize} strokeWidth={1.8} />;
    }
  };

  return <span className={`gl-badge gl-badge--${size} ${variant}`}>{renderIcon()}</span>;
}
