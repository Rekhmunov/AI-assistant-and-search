import {
  ClipboardEvent,
  FormEvent,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type Dispatch,
  type SetStateAction,
} from "react";
import { Bot, Mic, ArrowUp, FileText, X } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { FileUploadError, uploadFile, fetchMe, fetchSession, fetchAppConfig } from "../api/client";
import { ComposerAttachMenu } from "./ComposerAttachMenu";
import { ProUpgradeModal } from "./ProUpgradeModal";
import { MobileNewThreadButton } from "./MobileNewThreadButton";
import {
  ACCEPT_FILE_INPUT,
  MAX_ATTACHMENTS,
  MAX_FILE_BYTES_FREE,
  MAX_FILE_BYTES_PRO,
  resolveFileKind,
  type FileKind,
  validateFile,
} from "../constants/files";
import { useDesktopLayout } from "../hooks/useDesktopLayout";
import { useTypingPlaceholder } from "../hooks/useTypingPlaceholder";
import { useVoiceInput } from "../hooks/useVoiceInput";
import { t } from "../i18n";
import { extractClipboardImages, filesToFileList } from "../lib/clipboardImages";
import { prepareFileForUpload } from "../lib/compressImage";
import { authRequiredPath } from "../lib/authRedirect";
import { useAuthStore } from "../store/authStore";

export type AttachmentKind = "document" | "image";

export interface ComposerAttachment {
  id: string;
  filename: string;
  kind: AttachmentKind;
  previewUrl?: string;
}

interface Props {
  value: string;
  onChange: (v: string) => void;
  onSubmit: (payload: {
    query: string;
    attachmentIds: string[];
    attachments: ComposerAttachment[];
  }) => void;
  /** Первое сообщение в треде: нельзя отправить только вложение без текста */
  requireTextWithAttachments?: boolean;
  disabled?: boolean;
  placeholder?: string;
  attachments: ComposerAttachment[];
  onAttachmentsChange: Dispatch<SetStateAction<ComposerAttachment[]>>;
  docked?: boolean;
  animatedPlaceholder?: boolean;
  placeholderPhrases?: string[];
  /** Mobile layout: focus toolbar (+/send/mic), mic inline when unfocused */
  layoutMode?: "default" | "threadMobile" | "homeMobile";
  onNewChat?: () => void;
  onAgentClick?: () => void;
  /** Создание треда агента в процессе — блокируем повторный клик */
  agentStarting?: boolean;
  /** Ошибка запуска агента (показывается над композером) */
  agentError?: string | null;
  /** Тред агента: без модели и кнопки робота; вложения — для базы знаний и документов */
  agentMode?: boolean;
}

type UploadingItem = {
  localKey: string;
  filename: string;
  kind: AttachmentKind;
  previewUrl?: string;
};

export function SearchComposer({
  value,
  onChange,
  onSubmit,
  disabled,
  placeholder,
  attachments,
  onAttachmentsChange,
  docked = true,
  animatedPlaceholder = false,
  placeholderPhrases = [],
  requireTextWithAttachments = false,
  layoutMode = "default",
  onNewChat,
  onAgentClick,
  agentStarting = false,
  agentError = null,
  agentMode = false,
}: Props) {
  const token = useAuthStore((s) => s.token);
  const authPlan = useAuthStore((s) => s.user?.plan);
  const isDesktop = useDesktopLayout();
  const isMobileFocusLayout =
    (layoutMode === "threadMobile" || layoutMode === "homeMobile") && !isDesktop;
  const allFilesRef = useRef<HTMLInputElement>(null);
  const composerWrapRef = useRef<HTMLDivElement>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuggestPro, setUploadSuggestPro] = useState(false);
  const [uploading, setUploading] = useState<UploadingItem[]>([]);
  const [inputFocused, setInputFocused] = useState(false);
  const [mobileComposerOpen, setMobileComposerOpen] = useState(false);
  const [attachMenuOpen, setAttachMenuOpen] = useState(false);
  const modelMenuOpen = false;
  const [isDragOver, setIsDragOver] = useState(false);
  const dragCounterRef = useRef(0);
  const [proUpgradeModalOpen, setProUpgradeModalOpen] = useState(false);
  const [agentProModalOpen, setAgentProModalOpen] = useState(false);
  const [multiFileProModalOpen, setMultiFileProModalOpen] = useState(false);
  const blurTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const attachMenuOpenRef = useRef(false);
  const modelMenuOpenRef = useRef(false);
  const cancelledUploadsRef = useRef<Set<string>>(new Set());
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const hasComposerText = value.trim().length > 0;

  const engageMobileComposer = useCallback(() => {
    if (!isMobileFocusLayout) return;
    if (blurTimerRef.current) {
      clearTimeout(blurTimerRef.current);
      blurTimerRef.current = null;
    }
    setMobileComposerOpen(true);
  }, [isMobileFocusLayout]);

  const COMPOSER_MAX_HEIGHT_RATIO = 0.3;

  const getComposerMaxHeightPx = useCallback(() => {
    const vh = window.visualViewport?.height ?? window.innerHeight;
    return Math.max(48, Math.floor(vh * COMPOSER_MAX_HEIGHT_RATIO));
  }, []);

  const adjustTextareaHeight = useCallback(() => {
    const el = textareaRef.current;
    if (!el) return;
    const collapsedThreadBar =
      layoutMode === "threadMobile" &&
      !mobileComposerOpen &&
      !attachMenuOpenRef.current &&
      !modelMenuOpenRef.current &&
      !value.trim();
    if (collapsedThreadBar) {
      el.style.height = "44px";
      el.style.maxHeight = "44px";
      el.style.overflowY = "hidden";
      return;
    }
    const maxPx = getComposerMaxHeightPx();
    el.style.height = "0px";
    const scroll = el.scrollHeight;
    const next = Math.min(scroll, maxPx);
    el.style.height = `${next}px`;
    el.style.maxHeight = `${maxPx}px`;
    el.style.overflowY = scroll > maxPx ? "auto" : "hidden";
  }, [disabled, getComposerMaxHeightPx, layoutMode, mobileComposerOpen, value]);

  const { data: session } = useQuery({
    queryKey: ["session", token],
    queryFn: () => fetchSession(token),
  });
  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: () => fetchMe(token!),
    enabled: !!token,
  });
  const { data: appConfig } = useQuery({
    queryKey: ["app-config"],
    queryFn: fetchAppConfig,
    staleTime: 5 * 60_000,
  });
  const plan =
    me?.plan === "pro" || session?.user?.plan === "pro" || authPlan === "pro" ? "pro" : "free";
  const canAttachFiles = Boolean(token);
  const navigate = useNavigate();
  const location = useLocation();
  const goRegister = () => {
    navigate(authRequiredPath(`${location.pathname}${location.search}`));
  };
  const voiceBlockedForNonPro = plan !== "pro";
  // Лимиты из настроек админки (fallback на константы если конфиг не загружен)
  const maxBytesFree = ((appConfig?.max_upload_mb_free ?? 8)) * 1024 * 1024;
  const maxBytesPro = ((appConfig?.max_upload_mb_pro ?? 15)) * 1024 * 1024;
  const maxBytes = plan === "pro" ? maxBytesPro : maxBytesFree;

  const setUploadFailure = (message: string, suggestPro = false) => {
    setUploadError(message);
    setUploadSuggestPro(suggestPro);
  };

  const clearUploadFailure = () => {
    setUploadError(null);
    setUploadSuggestPro(false);
  };

  const valueRef = useRef(value);
  valueRef.current = value;
  const voiceBaseRef = useRef<string | null>(null);

  const voice = useVoiceInput(
    (text) => {
      if (voiceBaseRef.current == null) voiceBaseRef.current = valueRef.current;
      const base = voiceBaseRef.current.trim();
      const nextValue = base ? `${base} ${text}` : text;
      valueRef.current = nextValue;
      onChange(nextValue);
      if (isMobileFocusLayout && nextValue.trim()) {
        engageMobileComposer();
      }
    },
    token,
  );

  useEffect(() => {
    if (voice.state === "idle") voiceBaseRef.current = null;
  }, [voice.state]);

  const voiceActive = voice.state !== "idle";
  const composerExpanded = isMobileFocusLayout
    ? mobileComposerOpen || hasComposerText || attachMenuOpen || modelMenuOpen
    : inputFocused || attachMenuOpen || modelMenuOpen || hasComposerText;

  const openProUpgradeModal = () => setProUpgradeModalOpen(true);

  const handleVoiceToggle = () => {
    if (!token) {
      goRegister();
      return;
    }
    if (voiceBlockedForNonPro && voice.state === "idle") {
      openProUpgradeModal();
      return;
    }
    voice.toggle();
  };

  const totalCount = attachments.length + uploading.length;
  const isBusy = uploading.length > 0 || agentStarting;
  const atLimit = totalCount >= MAX_ATTACHMENTS;

  const LONG_PROMPT_THRESHOLD = 2000;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const q = value.trim();
    if (!q && attachments.length === 0) return;
    if (!q && attachments.length > 0 && requireTextWithAttachments) {
      setUploadFailure(t("attachmentTextRequired"));
      return;
    }
    if (disabled || isBusy) return;

    // Pro: если промпт > 2000 символов — конвертируем в .txt и отправляем как вложение
    if (plan === "pro" && q.length > LONG_PROMPT_THRESHOLD && canAttachFiles && !agentMode) {
      const canAdd = MAX_ATTACHMENTS - attachments.length - uploading.length > 0;
      if (canAdd) {
        const now = new Date();
        const dd = now.getDate().toString().padStart(2, "0");
        const mm = (now.getMonth() + 1).toString().padStart(2, "0");
        const filename = `prompt_${dd}.${mm}.${now.getFullYear()}.txt`;
        const file = new File([q], filename, { type: "text/plain" });
        const shortQuery =
          q.slice(0, 200).trimEnd() + "… [продолжение запроса в прикреплённом файле]";

        clearUploadFailure();
        try {
          const uploaded = await uploadFile(token ?? null, file, "document");
          const allAttachments = [
            ...attachments,
            { id: uploaded.id, filename: uploaded.filename, kind: "document" as const },
          ];
          onChange("");
          onAttachmentsChange([]);
          if (layoutMode === "threadMobile") {
            setMobileComposerOpen(false);
            setInputFocused(false);
            textareaRef.current?.blur();
          }
          onSubmit({
            query: shortQuery,
            attachmentIds: allAttachments.map((a) => a.id),
            attachments: allAttachments,
          });
        } catch {
          setUploadFailure("Не удалось прикрепить файл. Попробуйте ещё раз.");
        }
        return;
      }
    }

    if (layoutMode === "threadMobile") {
      setMobileComposerOpen(false);
      setInputFocused(false);
      textareaRef.current?.blur();
    } else if (isMobileFocusLayout) {
      engageMobileComposer();
    }
    onSubmit({
      query: q || t("analyzeFile"),
      attachmentIds: attachments.map((a) => a.id),
      attachments: [...attachments],
    });
    onAttachmentsChange([]);
  };

  const openPicker = (ref: React.RefObject<HTMLInputElement | null>) => {
    if (!canAttachFiles) {
      goRegister();
      return;
    }
    if (atLimit) {
      setUploadFailure(t("attachLimit", { n: MAX_ATTACHMENTS }));
      return;
    }
    clearUploadFailure();
    ref.current?.click();
  };

  const removeAttachment = (id: string) => {
    const removed = attachments.find((a) => a.id === id);
    if (removed?.previewUrl) URL.revokeObjectURL(removed.previewUrl);
    onAttachmentsChange(attachments.filter((x) => x.id !== id));
  };

  const removeUploading = (localKey: string) => {
    const removed = uploading.find((u) => u.localKey === localKey);
    if (removed?.previewUrl) URL.revokeObjectURL(removed.previewUrl);
    cancelledUploadsRef.current.add(localKey);
    setUploading((prev) => prev.filter((u) => u.localKey !== localKey));
  };

  const onFilesPicked = async (files: FileList | null, expected?: FileKind) => {
    if (!files?.length || !canAttachFiles) return;

    // Free users: maximum 1 file per upload
    const totalAlready = attachments.length + uploading.length;
    if (plan !== "pro" && (files.length > 1 || totalAlready >= 1)) {
      setMultiFileProModalOpen(true);
      return;
    }

    let slots = MAX_ATTACHMENTS - attachments.length - uploading.length;
    if (slots <= 0) {
      setUploadFailure(t("attachLimit", { n: MAX_ATTACHMENTS }));
      return;
    }

    const batch = Array.from(files).slice(0, slots);
    if (files.length > batch.length) {
      setUploadFailure(t("attachLimit", { n: MAX_ATTACHMENTS }));
    }

    for (const raw of batch) {
      const file = await prepareFileForUpload(raw);
      let kind = (await resolveFileKind(file, expected)) ?? "document";
      if (agentMode) {
        kind = "document";
      }
      const err = validateFile(file, maxBytes, plan, agentMode ? "document" : expected, kind);
      if (err) {
        if (err.suggestPro) {
          // Free пользователь превысил лимит → показываем Pro-модал
          setProUpgradeModalOpen(true);
        } else {
          setUploadFailure(err.message, false);
        }
        continue;
      }
      const localKey = `up-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      const previewUrl = kind === "image" ? URL.createObjectURL(file) : undefined;
      const pending: UploadingItem = { localKey, filename: file.name, kind, previewUrl };
      setUploading((prev) => [...prev, pending]);

      try {
        const uploaded = await uploadFile(token ?? null, file, kind);
        if (cancelledUploadsRef.current.delete(localKey)) {
          if (previewUrl) URL.revokeObjectURL(previewUrl);
          continue;
        }
        onAttachmentsChange((prev) => [
          ...prev,
          {
            id: uploaded.id,
            filename: uploaded.filename,
            kind,
            previewUrl,
          },
        ]);
      } catch (e) {
        if (e instanceof FileUploadError) {
          setUploadFailure(e.message, e.suggestPro);
        } else {
          setUploadFailure(t("attachUploadFailed"));
        }
        if (previewUrl) URL.revokeObjectURL(previewUrl);
      } finally {
        setUploading((prev) => prev.filter((u) => u.localKey !== localKey));
      }
    }
  };

  const resetInput = (ref: React.RefObject<HTMLInputElement | null>) => {
    if (ref.current) ref.current.value = "";
  };

  /** Keep expanded composer on toolbar taps (mobile); blur alone must not collapse. */
  const keepComposerEngaged = () => {
    engageMobileComposer();
  };

  const handleInputFocus = () => {
    if (blurTimerRef.current) {
      clearTimeout(blurTimerRef.current);
      blurTimerRef.current = null;
    }
    setInputFocused(true);
    engageMobileComposer();
    requestAnimationFrame(() => requestAnimationFrame(adjustTextareaHeight));
  };

  const handleInputBlur = () => {
    if (attachMenuOpenRef.current || modelMenuOpenRef.current) return;
    if (blurTimerRef.current) clearTimeout(blurTimerRef.current);
    blurTimerRef.current = setTimeout(() => {
      if (attachMenuOpenRef.current || modelMenuOpenRef.current) return;
      setInputFocused(false);
      blurTimerRef.current = null;
    }, 200);
  };

  const handlePaste = useCallback(
    (e: ClipboardEvent<HTMLTextAreaElement>) => {
      const images = extractClipboardImages(e.clipboardData);
      if (!images.length) return;

      e.preventDefault();
      if (!canAttachFiles) {
        goRegister();
        return;
      }
      if (atLimit) {
        setUploadFailure(t("attachLimit", { n: MAX_ATTACHMENTS }));
        return;
      }
      clearUploadFailure();
      void onFilesPicked(filesToFileList(images), "image");
    },
    [atLimit, canAttachFiles, clearUploadFailure, goRegister, onFilesPicked, setUploadFailure],
  );

  const handleDragEnter = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      dragCounterRef.current += 1;
      if (e.dataTransfer.types.includes("Files")) setIsDragOver(true);
    },
    [],
  );

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    e.dataTransfer.dropEffect = "copy";
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragCounterRef.current -= 1;
    if (dragCounterRef.current <= 0) {
      dragCounterRef.current = 0;
      setIsDragOver(false);
    }
  }, []);

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      dragCounterRef.current = 0;
      setIsDragOver(false);
      if (disabled) return;
      const files = e.dataTransfer.files;
      if (!files?.length) return;
      if (!canAttachFiles) {
        goRegister();
        return;
      }
      clearUploadFailure();
      void onFilesPicked(files);
    },
    [disabled, canAttachFiles, clearUploadFailure, goRegister, onFilesPicked, setUploadFailure],
  );

  const handleAttachMenuOpenChange = useCallback(
    (open: boolean) => {
      attachMenuOpenRef.current = open;
      setAttachMenuOpen(open);
      if (open) {
        engageMobileComposer();
        setInputFocused(true);
      }
    },
    [engageMobileComposer],
  );

  useEffect(() => {
    if (!isMobileFocusLayout || !mobileComposerOpen) return;

    const onPointerDown = (e: PointerEvent) => {
      if (value.trim()) return;
      if (voiceActive) return;
      if (attachMenuOpenRef.current || modelMenuOpenRef.current) return;
      const target = e.target as Node;
      if (composerWrapRef.current?.contains(target)) return;

      setMobileComposerOpen(false);
      setInputFocused(false);
      if (blurTimerRef.current) {
        clearTimeout(blurTimerRef.current);
        blurTimerRef.current = null;
      }
      textareaRef.current?.blur();
    };

    document.addEventListener("pointerdown", onPointerDown, true);
    return () => document.removeEventListener("pointerdown", onPointerDown, true);
  }, [isMobileFocusLayout, mobileComposerOpen, value, voiceActive]);

  useEffect(() => {
    if (layoutMode !== "threadMobile" || !disabled) return;
    setMobileComposerOpen(false);
    setInputFocused(false);
    if (blurTimerRef.current) {
      clearTimeout(blurTimerRef.current);
      blurTimerRef.current = null;
    }
    textareaRef.current?.blur();
  }, [disabled, layoutMode]);

  useEffect(
    () => () => {
      if (blurTimerRef.current) clearTimeout(blurTimerRef.current);
    },
    [],
  );

  const canSend =
    (value.trim().length > 0 || (attachments.length > 0 && !requireTextWithAttachments)) &&
    !disabled &&
    !isBusy;
  const hasAttachment = totalCount > 0;

  useLayoutEffect(() => {
    adjustTextareaHeight();
  }, [value, hasAttachment, composerExpanded, layoutMode, adjustTextareaHeight]);

  useEffect(() => {
    const onResize = () => adjustTextareaHeight();
    window.addEventListener("resize", onResize);
    window.visualViewport?.addEventListener("resize", onResize);
    window.visualViewport?.addEventListener("scroll", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      window.visualViewport?.removeEventListener("resize", onResize);
      window.visualViewport?.removeEventListener("scroll", onResize);
    };
  }, [adjustTextareaHeight]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => adjustTextareaHeight());
    ro.observe(el);
    return () => ro.disconnect();
  }, [adjustTextareaHeight]);
  const showTypingOverlay =
    animatedPlaceholder && !value.trim() && !disabled && !composerExpanded;
  const typingPlaceholder = useTypingPlaceholder(showTypingOverlay, placeholderPhrases);
  const staticPlaceholder = placeholder ?? t("searchPlaceholder");
  const textareaPlaceholder = inputFocused
    ? ""
    : showTypingOverlay
      ? " "
      : staticPlaceholder;

  const showComposerToolbar = isMobileFocusLayout && composerExpanded;
  const showAttachInToolbar = showComposerToolbar;
  const showSendInToolbar = showComposerToolbar;
  const showInlineMic = isMobileFocusLayout && !composerExpanded;
  const showDefaultRow = !isMobileFocusLayout;
  const useDesktopStackedLayout = isDesktop && showDefaultRow;

  const handleDirectPick = () => {
    engageMobileComposer();
    openPicker(allFilesRef);
  };

  const handleAgentClick = () => {
    if (!onAgentClick) return;
    if (!token) {
      goRegister();
      return;
    }
    onAgentClick();
  };

  // На десктопе иконка робота есть в левом меню — в поле ввода не дублируем
  const agentButton =
    !agentMode && onAgentClick && !isDesktop ? (
      <button
        type="button"
        className="composer-icon"
        aria-label={t("agentModeButton")}
        title={t("agentModeButton")}
        disabled={disabled || isBusy}
        onPointerDown={isMobileFocusLayout ? keepComposerEngaged : undefined}
        onClick={handleAgentClick}
      >
        <AgentBotIcon />
      </button>
    ) : null;

  const attachMenu = (
    <ComposerAttachMenu
      disabled={disabled || isBusy || atLimit}
      directPick
      onDirectPick={handleDirectPick}
      keepFocusOnPress={isMobileFocusLayout}
      onOpenChange={useDesktopStackedLayout ? undefined : handleAttachMenuOpenChange}
    />
  );

  const renderMicButton = (engageOnPress: boolean) => (
    <button
      type="button"
      className={`composer-icon${voice.state === "recording" ? " recording" : ""}`}
      aria-label={t("voiceInput")}
      aria-pressed={voice.state === "recording"}
      disabled={disabled || voice.state === "transcribing"}
      onPointerDown={
        engageOnPress && !useDesktopStackedLayout ? keepComposerEngaged : undefined
      }
      onClick={handleVoiceToggle}
    >
      <MicIcon recording={voice.state === "recording"} />
    </button>
  );

  const sendButton = (
    <button
      type="submit"
      className="composer-send"
      disabled={!canSend}
      aria-label={t("send")}
      onPointerDown={useDesktopStackedLayout ? undefined : keepComposerEngaged}
    >
      <SendIcon />
    </button>
  );

  const modelSelector = null;

  const clearButton = hasComposerText ? (
    <button
      type="button"
      className="composer-icon composer-icon--clear"
      aria-label={t("composerClearInput")}
      disabled={disabled}
      onPointerDown={isMobileFocusLayout ? keepComposerEngaged : undefined}
      onClick={() => onChange("")}
    >
      <CloseIcon />
    </button>
  ) : null;

  return (
    <div
      ref={composerWrapRef}
      className={`composer-wrap${docked ? " composer-wrap--docked" : " composer-wrap--inline"}${isMobileFocusLayout ? " composer-wrap--thread-mobile" : ""}${composerExpanded && isMobileFocusLayout ? " composer-wrap--focused" : ""}${isDragOver ? " composer-wrap--dragover" : ""}`}
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      {isDragOver && (
        <div className="composer-drop-overlay" aria-hidden>
          <span className="composer-drop-label">Перетащите файл сюда</span>
        </div>
      )}
      {voice.state === "recording" && (
        <p className="composer-voice-status">Слушаю… текст появляется в поле по мере записи</p>
      )}
      {(uploadError || voice.error || agentError) && (
        <div className="composer-error-wrap">
          <p className="composer-error">{agentError || uploadError || voice.error}</p>
          {uploadSuggestPro && uploadError && (
            <Link to="/profile" className="composer-error-upgrade">
              {t("upgradePro")}
            </Link>
          )}
        </div>
      )}
      <div className={`composer-outer-row${isMobileFocusLayout ? " composer-outer-row--thread-mobile" : ""}`}>
      <form
        className={`search-composer${hasAttachment ? " search-composer--with-attachment" : ""}${isMobileFocusLayout ? " search-composer--thread-mobile" : ""}${composerExpanded && isMobileFocusLayout ? " search-composer--focused" : ""}${isMobileFocusLayout && !composerExpanded ? " search-composer--collapsed" : ""}${useDesktopStackedLayout ? " search-composer--desktop-stacked" : ""}`}
        onSubmit={handleSubmit}
      >
        {hasAttachment && (
          <div className="composer-attachments">
            {attachments.map((a) => (
              <AttachmentChip
                key={a.id}
                filename={a.filename}
                kind={a.kind}
                previewUrl={a.previewUrl}
                onRemove={() => removeAttachment(a.id)}
              />
            ))}
            {uploading.map((u) => (
              <AttachmentChip
                key={u.localKey}
                filename={u.filename}
                kind={u.kind}
                previewUrl={u.previewUrl}
                processing
                onRemove={() => removeUploading(u.localKey)}
              />
            ))}
          </div>
        )}

        <input
            ref={allFilesRef}
            type="file"
            accept={ACCEPT_FILE_INPUT}
            multiple
            hidden
            onChange={(e) => {
              void onFilesPicked(e.target.files);
              resetInput(allFilesRef);
            }}
          />

        {useDesktopStackedLayout ? (
          <>
            <div className="composer-row composer-row--text-only composer-row--desktop-input">
              <div className="composer-input-wrap">
                {showTypingOverlay && typingPlaceholder && (
                  <span className="composer-placeholder-typing" aria-hidden>
                    {typingPlaceholder}
                    <span className="composer-placeholder-caret" />
                  </span>
                )}
                <textarea
                  ref={textareaRef}
                  className="composer-input"
                  rows={2}
                  value={value}
                  placeholder={textareaPlaceholder}
                  disabled={disabled}
                  enterKeyHint="enter"
                  onFocus={handleInputFocus}
                  onBlur={handleInputBlur}
                  onChange={(e) => {
                    onChange(e.target.value);
                    requestAnimationFrame(adjustTextareaHeight);
                  }}
                  onPaste={handlePaste}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      if (canSend) handleSubmit(e as unknown as FormEvent);
                    }
                  }}
                />
              </div>
            </div>
            <div className="composer-toolbar composer-toolbar--desktop">
              {attachMenu}
              {agentButton}
              <div className="composer-toolbar-actions">
                {clearButton}
                {modelSelector}
                {renderMicButton(true)}
                {sendButton}
              </div>
            </div>
          </>
        ) : (
          <>
            <div className={`composer-row${showComposerToolbar ? " composer-row--text-only" : ""}`}>
              {showDefaultRow && attachMenu}
              {showDefaultRow && agentButton}
              <div className="composer-input-wrap">
                {showTypingOverlay && typingPlaceholder && (
                  <span className="composer-placeholder-typing" aria-hidden>
                    {typingPlaceholder}
                    <span className="composer-placeholder-caret" />
                  </span>
                )}
                <textarea
                  ref={textareaRef}
                  className="composer-input"
                  rows={1}
                  value={value}
                  placeholder={textareaPlaceholder}
                  disabled={disabled}
                  enterKeyHint="enter"
                  onFocus={handleInputFocus}
                  onBlur={handleInputBlur}
                  onChange={(e) => {
                    onChange(e.target.value);
                    requestAnimationFrame(adjustTextareaHeight);
                  }}
                  onPaste={handlePaste}
                />
              </div>
              {showInlineMic && renderMicButton(false)}
              {showDefaultRow && (
                <>
                  {modelSelector}
                  {renderMicButton(true)}
                  {sendButton}
                </>
              )}
            </div>

            {showComposerToolbar && (
              <div
                className="composer-toolbar"
                onPointerDownCapture={isMobileFocusLayout ? keepComposerEngaged : undefined}
              >
                {showAttachInToolbar && (
                  <ComposerAttachMenu
                    disabled={disabled || isBusy || atLimit}
                    directPick
                    onDirectPick={handleDirectPick}
                    keepFocusOnPress={isMobileFocusLayout}
                    onOpenChange={handleAttachMenuOpenChange}
                  />
                )}
                {showComposerToolbar && agentButton}
                <div className="composer-toolbar-actions">
                  {modelSelector}
                  {renderMicButton(true)}
                  {showSendInToolbar && sendButton}
                </div>
              </div>
            )}
          </>
        )}
      </form>

      {isMobileFocusLayout && layoutMode === "threadMobile" && !composerExpanded && onNewChat && (
        <MobileNewThreadButton onClick={onNewChat} />
      )}
      </div>
      <ProUpgradeModal
        open={proUpgradeModalOpen}
        onClose={() => setProUpgradeModalOpen(false)}
      />
      <ProUpgradeModal
        open={agentProModalOpen}
        onClose={() => setAgentProModalOpen(false)}
        title={t("agentProModalTitle")}
        description={t("agentProModalDescription")}
      />
      <ProUpgradeModal
        open={multiFileProModalOpen}
        onClose={() => setMultiFileProModalOpen(false)}
        title="Ограничение бесплатного тарифа"
        description="На вашем тарифе доступна загрузка одного файла за раз."
      />
    </div>
  );
}

function AgentBotIcon() {
  return <Bot width={20} height={20} strokeWidth={1.8} aria-hidden />;
}

function AttachmentChip({
  filename,
  kind,
  previewUrl,
  processing,
  onRemove,
}: {
  filename: string;
  kind: AttachmentKind;
  previewUrl?: string;
  processing?: boolean;
  onRemove?: () => void;
}) {
  const isImagePreview = kind === "image" && Boolean(previewUrl);

  if (isImagePreview) {
    return (
      <div
        className={`composer-attachment composer-attachment--image${processing ? " composer-attachment--processing" : ""}`}
      >
        <div className="composer-attachment-image-wrap">
          <img src={previewUrl} alt="" className="composer-attachment-thumb" />
          {onRemove && (
            <button
              type="button"
              className="composer-attachment-remove composer-attachment-remove--image"
              aria-label={t("attachRemove")}
              onPointerDown={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onClick={(e) => {
                e.stopPropagation();
                onRemove();
              }}
            >
              <CloseIcon />
            </button>
          )}
        </div>
        {processing && (
          <span className="composer-attachment-status" aria-live="polite">
            {t("attachProcessing")}
          </span>
        )}
      </div>
    );
  }

  return (
    <div
      className={`composer-attachment${processing ? " composer-attachment--processing" : ""}`}
    >
      <FileDocIcon />
      <span className="composer-attachment-name" title={filename}>
        {processing ? t("attachProcessing") : filename}
      </span>
      {onRemove && (
        <button
          type="button"
          className="composer-attachment-remove"
          aria-label={t("attachRemove")}
          onPointerDown={(e) => {
            e.preventDefault();
            e.stopPropagation();
          }}
          onClick={(e) => {
            e.stopPropagation();
            onRemove();
          }}
        >
          <CloseIcon />
        </button>
      )}
    </div>
  );
}

function MicIcon({ recording }: { recording?: boolean }) {
  return <Mic width={20} height={20} strokeWidth={1.8} aria-hidden fill={recording ? "currentColor" : "none"} />;
}

function SendIcon() {
  return <ArrowUp width={18} height={18} strokeWidth={2} aria-hidden />;
}

function FileDocIcon() {
  return <FileText width={18} height={18} strokeWidth={1.6} aria-hidden className="composer-attachment-icon" />;
}

function CloseIcon() {
  return <X width={14} height={14} strokeWidth={2} aria-hidden />;
}
