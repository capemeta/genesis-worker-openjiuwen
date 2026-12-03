/**
 * AuthorizationPrompt — 授权 / 操作确认吸附条
 *
 * 吸附在输入框正上方（不随消息滚动）。复用后端下发的选项
 * （如 本次允许 / 总是允许 / 拒绝），按语义重排按钮顺序，文案原样呈现；
 * 选项值原样回传，不改任何后端行为。确认后不在对话中回显。
 *
 * 选项语义匹配与回答装配在 ./promptRouting：选项取值先按后端词表归一化，
 * 匹配一律先认用户点的那个选项；某道题对不上时禁用按钮，不再拿首个选项顶替。
 *
 * 结构：标题行（后端 header，如「权限审批: write_file」）+ 动作按钮；
 * Reviewer reasons use literal text; other permission bodies retain Markdown.
 * 动作按钮 hover 说明用 portal 挂到 body，避免被容器 overflow 截断。
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Check, ChevronDown, Copy, Loader2, ShieldAlert } from 'lucide-react';
import type { AskUserQuestionPayload, Question, UserAnswer } from '../../types';
import { formatToolArguments } from '../../utils';
import { writeClipboard } from '../../utils/writeClipboard';
import {
  buildAuthorizationAnswers,
  canApplyAuthorizationAction,
  resolveAuthorizationActions,
  type ResolvedAction,
} from './promptRouting';
import { AutoReviewerDetails } from '../ChatPanel/AutoReviewerStatus';
import { permissionQuestionKind } from '../../stores/pendingQuestionQueue';
import { translatePermissionText } from './permissionTextI18n';
import { isEnterprise } from '../../edition';

interface AuthorizationPromptProps {
  pending: AskUserQuestionPayload;
  onSubmit: (requestId: string, answers: UserAnswer[], source?: string) => Promise<boolean>;
}

/** 与旧版 InlineQuestionCard 一致的 Tailwind Typography 类，保证正文渲染观感。 */
const PROSE_CLS =
  'prose prose-sm max-w-none prose-headings:font-semibold prose-headings:text-sm prose-ul:my-1 prose-li:my-0 prose-li:pl-1';

/** 首个非空行，用于收起态渲染。 */
function firstLine(text: string): string {
  return (text || '').split('\n').map((l) => l.trim()).find(Boolean) ?? '';
}

const COMMAND_PREFIX_RE =
  /^(?:exec|bash|sh|zsh|cmd|powershell|pwsh|python3?|node|npm|pnpm|yarn|uv|git|curl|wget|rm|mv|cp|chmod|chown|sudo|docker|kubectl|ssh|scp|tar|cat|sed|awk)\b/i;
const PATH_LIKE_RE = /(?:[A-Za-z]:\\|\/[\w.-]+\/|~\/|\.\.?\/)/;
const MARKDOWN_SYNTAX_RE = /(?:^#{1,6}\s|^[-*+]\s|^>\s|\*\*|\[[^\]]+\]\([^)]+\))/;

/** 判断收起态单行摘要是否更像命令或文件路径，便于切换等宽字体提升审阅可读性。 */
function looksLikeCommandText(text: string): boolean {
  const trimmed = text.trim();
  if (!trimmed || MARKDOWN_SYNTAX_RE.test(trimmed)) return false;
  return COMMAND_PREFIX_RE.test(trimmed) || PATH_LIKE_RE.test(trimmed);
}

export function formatPermissionPayload(payload: unknown): string {
  if (payload && typeof payload === 'object' && !Array.isArray(payload)) {
    return formatToolArguments(payload as Record<string, unknown>);
  }
  try {
    return JSON.stringify(payload, null, 2) ?? String(payload);
  } catch {
    return String(payload);
  }
}

export function AuthorizationQuestionDetails({
  questions,
  requestId,
}: {
  questions: Question[];
  requestId: string;
}) {
  const { t, i18n } = useTranslation();
  const count = questions.length;
  return (
    <>
      {questions.map((question, index) => (
        <div
          className="auth-prompt__body-item"
          data-testid={`authorization-question-${index}`}
          data-variant={index}
          key={question.card_id || `${requestId}-${index}`}
        >
          {count > 1 && question.header && (
            <div
              className="auth-prompt__body-header"
              data-testid="interaction-slot-auth-body-item-header"
            >
              {translatePermissionText(question.header, i18n.language)}
            </div>
          )}
          <AutoReviewerDetails reviewer={question.reviewer_metadata} />
          {question.reviewer_metadata ? (
            <div className="whitespace-pre-wrap break-words" data-testid="interaction-slot-auth-reason">
              {translatePermissionText(question.question, i18n.language)}
            </div>
          ) : (
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {translatePermissionText(question.question, i18n.language)}
            </ReactMarkdown>
          )}
          {question.matched_rule && isEnterprise() && (
            <p
              className="mt-3 text-xs text-text-muted"
              data-testid="interaction-slot-matched-rule"
              data-variant={index}
            >
              <span data-testid="interaction-slot-matched-rule-label">
                {t('authPrompt.matchedRule')}:{' '}
              </span>
              <code className="whitespace-pre-wrap break-words text-text">{question.matched_rule}</code>
            </p>
          )}
          {question.tool_payload !== undefined && (
            <details
              className="mt-3 rounded-lg border border-border bg-card p-3 text-xs"
              data-testid={`permission-tool-payload-${index}`}
            >
              <summary className="cursor-pointer font-semibold text-text">
                {t('authPrompt.toolPayload.title')}
              </summary>
              <div className="mt-2 text-text-muted">
                {t('authPrompt.toolPayload.notice')}
              </div>
              <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap break-words text-text">
                {formatPermissionPayload(question.tool_payload)}
              </pre>
            </details>
          )}
        </div>
      ))}
    </>
  );
}

/** hover 说明气泡：portal 到 body，始终最上层、不被容器截断且自动避让视口边缘。 */
function HoverTip({
  text,
  className,
  children,
}: {
  text: string;
  className?: string;
  children: React.ReactNode;
}) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);

  const show = useCallback(() => {
    const rect = wrapRef.current?.getBoundingClientRect();
    if (!rect) return;
    const centerX = rect.left + rect.width / 2;
    const vw = typeof window !== 'undefined' ? window.innerWidth : 0;
    const clampedX = vw > 300 ? Math.min(Math.max(centerX, 144), vw - 144) : centerX;
    setPos({ left: clampedX, top: rect.top - 10 });
  }, []);
  const hide = useCallback(() => setPos(null), []);

  return (
    <div
      className={className ? `auth-prompt__action-wrap ${className}` : 'auth-prompt__action-wrap'}
      ref={wrapRef}
      onMouseEnter={show}
      onMouseLeave={hide}
      onFocus={show}
      onBlur={hide}
    >
      {children}
      {text && pos &&
        createPortal(
          <span
            className="auth-tip-portal"
            role="tooltip"
            style={{ left: pos.left, top: pos.top }}
            data-testid="interaction-slot-auth-action-tip"
          >
            {text}
          </span>,
          document.body,
        )}
    </div>
  );
}

export function AuthorizationPrompt({ pending, onSubmit }: AuthorizationPromptProps) {
  const { t, i18n } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  const [submittingKey, setSubmittingKey] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const submitting = submittingKey !== null;

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
    };
  }, []);

  const questions = pending.questions ?? [];
  const primary = questions[0];
  const smart = pending.source === 'permission_interrupt' && permissionQuestionKind(questions) === 'smart';

  const isConfirm = pending.source === 'confirm_interrupt';
  const count = questions.length;

  // 按钮的 label/description 原样使用后端下发的文案；semantic 判定用的是选项取值
  // （客户端已按后端词表归一化），排序与语义分类不受写法影响。展示层再叠一层已知
  // 短语的前端翻译（非中文语言下），查不到的原样显示。
  // applicable 为 false 表示这道动作落不到每一张卡上：按钮禁用并给出提示，
  // 而不是拿该卡的首个选项顶替用户点击。
  const actions = useMemo(
    () =>
      resolveAuthorizationActions(questions).map((action) => ({
        ...action,
        label: translatePermissionText(action.label, i18n.language),
        tip: translatePermissionText(action.tip, i18n.language),
        applicable: canApplyAuthorizationAction(questions, action, smart),
      })),
    [questions, smart, i18n.language],
  );

  const handlePick = useCallback(
    async (picked: ResolvedAction, actionKey: string) => {
      if (submitting) return;
      // 先装配答案：对不上就不提交，且不能占住 submitting。
      const answers = buildAuthorizationAnswers(questions, picked, smart);
      if (!answers) return;
      setSubmittingKey(actionKey);
      try {
        await onSubmit(pending.request_id, answers, pending.source);
      } finally {
        setSubmittingKey(null);
      }
    },
    [submitting, onSubmit, pending, questions, smart],
  );

  const copyPayload = useMemo(
    () =>
      questions
        .map((q) => (q.question || '').trim())
        .filter(Boolean)
        .join('\n\n'),
    [questions],
  );

  const handleCopy = useCallback(async () => {
    if (!copyPayload) return;
    const ok = await writeClipboard(copyPayload);
    if (!ok) return;
    setCopied(true);
    if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
    copyTimerRef.current = setTimeout(() => {
      setCopied(false);
      copyTimerRef.current = null;
    }, 1500);
  }, [copyPayload]);

  if (!primary) return null;

  const fallbackTitle = isConfirm ? t('authPrompt.titleConfirm') : t('authPrompt.title');
  const title = translatePermissionText(primary.header, i18n.language).trim() || fallbackTitle;
  const collapsedSummary = translatePermissionText(firstLine(primary.question), i18n.language);
  const isMonoPreview = !expanded && looksLikeCommandText(collapsedSummary);

  return (
    <div
      className="auth-prompt"
      role="alertdialog"
      aria-label={title}
      data-testid="interaction-slot-auth-prompt"
      data-request-id={pending.request_id}
      data-card-ids={questions
        .map(question => question.card_id)
        .filter(Boolean)
        .join(',')}
    >
      <div
        className="auth-prompt__bar"
        role="button"
        tabIndex={0}
        aria-expanded={expanded}
        data-testid="interaction-slot-auth-bar"
        onClick={() => setExpanded((v) => !v)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            setExpanded((v) => !v);
          }
        }}
      >
        <div className="auth-prompt__head" data-testid="interaction-slot-auth-head">
          <span className="auth-prompt__badge" aria-hidden="true">
            <ShieldAlert
              className="auth-prompt__icon"
              size={15}
              strokeWidth={2.1}
              data-testid="interaction-slot-auth-icon"
            />
          </span>
          <span
            className="auth-prompt__title"
            title={title}
            data-testid="interaction-slot-auth-title"
          >
            {title}
          </span>
          {count > 1 && (
            <span className="auth-prompt__count" data-testid="interaction-slot-auth-count">
              ({count})
            </span>
          )}
        </div>

        <span className="auth-prompt__toggle" data-testid="interaction-slot-auth-toggle">
          <span className="auth-prompt__toggle-label">
            {expanded ? t('authPrompt.collapse') : t('authPrompt.expand')}
          </span>
          <ChevronDown
            className={`auth-prompt__chevron${expanded ? ' auth-prompt__chevron--open' : ''}`}
            size={14}
            strokeWidth={2}
            data-testid="interaction-slot-auth-chevron"
          />
        </span>
      </div>

      <div
        className={`auth-prompt__surface${isMonoPreview ? ' auth-prompt__surface--mono' : ''}${
          expanded ? ' auth-prompt__surface--expanded' : ' auth-prompt__surface--collapsed'
        }`}
        onClick={() => {
          if (expanded) return;
          const selectedText = typeof window !== 'undefined' ? window.getSelection?.()?.toString() : '';
          if (!selectedText) setExpanded(true);
        }}
      >
        <div
          className={
            expanded
              ? `auth-prompt__body ${PROSE_CLS}`
              : 'auth-prompt__body auth-prompt__body--collapsed'
          }
          data-testid="interaction-slot-auth-body"
          data-variant={expanded ? 'expanded' : 'collapsed'}
        >
          {expanded ? (
            <AuthorizationQuestionDetails questions={questions} requestId={pending.request_id} />
          ) : (
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{collapsedSummary}</ReactMarkdown>
          )}
        </div>
        {copyPayload && (
          <button
            type="button"
            className={`auth-prompt__copy${copied ? ' auth-prompt__copy--copied' : ''}`}
            aria-label={copied ? t('authPrompt.copied') : t('authPrompt.copy')}
            title={copied ? t('authPrompt.copied') : t('authPrompt.copy')}
            onClick={(e) => {
              e.stopPropagation();
              void handleCopy();
            }}
            data-testid="interaction-slot-auth-copy-button"
            data-variant={copied ? 'copied' : 'idle'}
          >
            {copied ? <Check size={13} strokeWidth={2.2} /> : <Copy size={13} strokeWidth={1.9} />}
          </button>
        )}
      </div>

      {/* 动作按钮区位于底部独立操作栏，不触发展开/收起 */}
      <div
        className="auth-prompt__footer"
        onClick={(e) => e.stopPropagation()}
        data-testid="interaction-slot-auth-footer"
      >
        <div
          className="auth-prompt__actions"
          data-testid="interaction-slot-auth-actions"
        >
          {actions.map((action) => {
            const actionKey = action.semantic + action.option.label;
            const isBusy = submittingKey === actionKey;
            return (
              <HoverTip
                text={action.applicable ? action.tip : t('authPrompt.unavailable')}
                className={action.semantic === 'reject' ? 'auth-prompt__action-wrap--reject' : undefined}
                key={actionKey}
              >
                <button
                  type="button"
                  className={`auth-prompt__btn auth-prompt__btn--${action.semantic}`}
                  disabled={submitting || !action.applicable}
                  aria-disabled={!action.applicable}
                  aria-busy={isBusy || undefined}
                  title={action.applicable ? undefined : t('authPrompt.unavailable')}
                  onClick={() => handlePick(action, actionKey)}
                  data-testid="interaction-slot-auth-action-button"
                  data-variant={action.semantic}
                >
                  {isBusy && <Loader2 className="auth-prompt__btn-spinner" size={13} strokeWidth={2.2} />}
                  <span>{action.label}</span>
                </button>
              </HoverTip>
            );
          })}
        </div>
      </div>
    </div>
  );
}
