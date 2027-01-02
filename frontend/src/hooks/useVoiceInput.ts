import { useCallback, useRef, useState } from "react";
import { reportVoiceClient, transcribeVoice } from "../api/client";
import { t } from "../i18n";
import { getMaxPlatform, isIosLikeDevice, isMaxWebApp } from "../lib/maxApp";
import { isMaxWavCaptureSupported, MaxWavRecorder } from "../lib/maxWavRecorder";

type VoiceState = "idle" | "recording" | "transcribing";

const MAX_RECORD_MS = 5 * 60_000;
const PARTIAL_CHUNK_MS = 4_000;

function getSpeechRecognitionCtor(): (new () => SpeechRecognition) | null {
  if (typeof window === "undefined") return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

function preferServerStt(): boolean {
  // MAX WebView: Web Speech часто есть, но не работает — только запись + серверный STT.
  if (isMaxWebApp()) return true;
  if (typeof MediaRecorder === "undefined") return false;
  return !getSpeechRecognitionCtor();
}

/** В приложении MediaRecorder бывает ненадёжен — пишем PCM/WAV через Web Audio. */
function useWavCapture(): boolean {
  return isMaxWavCaptureSupported();
}

function preferMp4Recording(): boolean {
  return getMaxPlatform() === "ios" || isIosLikeDevice();
}

/** В MAX WebView финальный chunk часто приходит после onstop — нужна пауза перед сборкой blob. */
function blobFinalizeDelayMs(): number {
  if (isMaxWebApp()) return 750;
  if (preferMp4Recording()) return 450;
  return 0;
}

/** В MAX — периодические chunk'и; иначе iOS без timeslice, Android 250 ms. */
function useRecorderTimesliceMs(): number | undefined {
  if (isMaxWebApp()) return 400;
  return preferMp4Recording() ? undefined : 250;
}

const MAX_STOP_FLUSH_MS = 120;

function recorderMimeCandidates(): string[] {
  return preferMp4Recording()
    ? [
        "audio/mp4",
        "audio/aac",
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/ogg;codecs=opus",
      ]
    : [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/mp4",
        "audio/aac",
        "audio/ogg;codecs=opus",
      ];
}

function guessRecordingMime(blob: Blob, recorderMime: string): string {
  const fromBlob = (blob.type || "").split(";")[0].trim().toLowerCase();
  if (fromBlob && fromBlob !== "application/octet-stream") {
    return fromBlob;
  }
  const fromRec = (recorderMime || "").split(";")[0].trim().toLowerCase();
  if (fromRec) return fromRec;
  if (preferMp4Recording()) return "audio/mp4";
  return "audio/webm";
}

function createMediaRecorder(stream: MediaStream): { recorder: MediaRecorder; mimeType: string } {
  if (typeof MediaRecorder === "undefined") {
    throw new Error("recorder_unsupported");
  }
  const tried = new Set<string>();
  for (const candidate of recorderMimeCandidates()) {
    if (!MediaRecorder.isTypeSupported(candidate)) continue;
    tried.add(candidate);
    try {
      const recorder = new MediaRecorder(stream, { mimeType: candidate });
      return { recorder, mimeType: recorder.mimeType || candidate };
    } catch {
      /* next candidate */
    }
  }
  try {
    const recorder = new MediaRecorder(stream);
    return { recorder, mimeType: recorder.mimeType || "audio/webm" };
  } catch {
    throw new Error("recorder_unsupported");
  }
}

function mapVoiceStartError(err: unknown): string {
  if (!(err instanceof Error)) {
    return t("voiceStartFailed");
  }
  if (err.message === "recorder_unsupported" || err.message === "audio_context_unsupported") {
    return t("voiceUnavailableMax");
  }
  const name = err.name;
  if (name === "NotAllowedError" || name === "PermissionDeniedError") {
    return isMaxWebApp() ? t("voiceMicDeniedMax") : t("voiceMicDenied");
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError") {
    return t("voiceMicNotFound");
  }
  if (name === "NotReadableError" || name === "TrackStartError") {
    return t("voiceMicBusy");
  }
  if (import.meta.env.DEV) {
    console.warn("voice start failed:", name, err.message);
  }
  return t("voiceStartFailed");
}

function getRecognitionError(ev: Event): string {
  const err = (ev as SpeechRecognitionErrorEvent).error;
  return typeof err === "string" ? err : "";
}

function collectFinalTranscript(ev: SpeechRecognitionEvent): string {
  let text = "";
  for (let i = 0; i < ev.results.length; i++) {
    const chunk = ev.results[i];
    if (chunk.isFinal) {
      text += chunk[0]?.transcript ?? "";
    }
  }
  return text.trim();
}

/** Голосовой ввод: Web Speech API в браузере; в MAX — запись + сервер (Yandex STT). */
export function useVoiceInput(onText: (text: string) => void, token: string | null = null) {
  const [state, setState] = useState<VoiceState>("idle");
  const [error, setError] = useState<string | null>(null);

  const recognitionRef = useRef<SpeechRecognition | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const wavRecorderRef = useRef<MaxWavRecorder | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const recorderMimeRef = useRef<string>("audio/webm");
  const transcriptRef = useRef("");
  const recordingRef = useRef(false);
  const startedAtRef = useRef(0);
  const userStopRef = useRef(false);
  const autoStopTimerRef = useRef<number | null>(null);
  const partialTimerRef = useRef<number | null>(null);
  const partialQueueRef = useRef<Promise<void>>(Promise.resolve());
  const partialTextRef = useRef(false);
  const sessionTextRef = useRef("");

  const clearAutoStop = useCallback(() => {
    if (autoStopTimerRef.current !== null) {
      window.clearTimeout(autoStopTimerRef.current);
      autoStopTimerRef.current = null;
    }
    if (partialTimerRef.current !== null) {
      window.clearInterval(partialTimerRef.current);
      partialTimerRef.current = null;
    }
  }, []);

  const releaseMic = useCallback(() => {
    clearAutoStop();
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    recorderRef.current = null;
    wavRecorderRef.current?.abort();
    wavRecorderRef.current = null;
    chunksRef.current = [];
  }, [clearAutoStop]);

  const finishBrowserSession = useCallback(
    (opts?: { showNoSpeech?: boolean }) => {
      recordingRef.current = false;
      releaseMic();
      recognitionRef.current = null;

      const text = transcriptRef.current.trim();
      transcriptRef.current = "";

      if (text) {
        onText(text);
        setError(null);
        setState("idle");
        return;
      }

      const elapsed = Date.now() - startedAtRef.current;
      if (opts?.showNoSpeech && elapsed >= 600) {
        setError(t("voiceNoSpeech"));
      }
      setState("idle");
    },
    [onText, releaseMic],
  );

  const transcribeChunk = useCallback(
    async (blob: Blob, mimeHint: string, opts?: { final?: boolean }) => {
      const elapsed = Date.now() - startedAtRef.current;
      if (opts?.final) setState("transcribing");
      try {
        const res = await transcribeVoice(token, blob, mimeHint);
        const text = res.text.trim();
        if (text) {
          partialTextRef.current = true;
          sessionTextRef.current = sessionTextRef.current
            ? `${sessionTextRef.current} ${text}`
            : text;
          onText(sessionTextRef.current);
          setError(null);
        } else if (opts?.final && !partialTextRef.current) {
          setError(t("voiceNoSpeech"));
        }
      } catch (e) {
        const message = e instanceof Error ? e.message : t("voiceRecognizeFailed");
        void reportVoiceClient({
          event: opts?.final ? "upload_error" : "partial_error",
          bytes: blob.size,
          platform: getMaxPlatform(),
          max_webapp: isMaxWebApp(),
          mime: mimeHint || blob.type,
          elapsed_ms: elapsed,
          error: message,
        });
        setError(
          partialTextRef.current
            ? "Часть записи уже в поле. Последний фрагмент распознать не удалось."
            : message,
        );
      }
    },
    [onText, token],
  );

  const enqueueChunk = useCallback(
    (blob: Blob, mimeHint: string, opts?: { final?: boolean }) => {
      partialQueueRef.current = partialQueueRef.current
        .catch(() => undefined)
        .then(() => transcribeChunk(blob, mimeHint, opts));
      return partialQueueRef.current;
    },
    [transcribeChunk],
  );

  const uploadRecording = useCallback(
    async (blob: Blob, mimeHint?: string) => {
    setState("transcribing");
      const elapsed = Date.now() - startedAtRef.current;
      void reportVoiceClient({
        event: "upload_start",
        bytes: blob.size,
        platform: getMaxPlatform(),
        max_webapp: isMaxWebApp(),
        mime: mimeHint || blob.type,
        elapsed_ms: elapsed,
      });
      try {
        const res = await transcribeVoice(token, blob, mimeHint);
        const text = res.text.trim();
        if (!text) {
          void reportVoiceClient({
            event: "empty_text",
            bytes: blob.size,
            platform: getMaxPlatform(),
            max_webapp: isMaxWebApp(),
            mime: mimeHint || blob.type,
            elapsed_ms: elapsed,
          });
          setError(t("voiceNoSpeech"));
        } else {
          onText(text);
          setError(null);
        }
      } catch (e) {
        const message = e instanceof Error ? e.message : t("voiceRecognizeFailed");
        void reportVoiceClient({
          event: "upload_error",
          bytes: blob.size,
          platform: getMaxPlatform(),
          max_webapp: isMaxWebApp(),
          mime: mimeHint || blob.type,
          elapsed_ms: elapsed,
          error: message,
        });
        setError(message);
      } finally {
        releaseMic();
        recordingRef.current = false;
        setState("idle");
      }
    },
    [onText, releaseMic, token],
  );

  const stopMaxWavRecording = useCallback(() => {
    if (!recordingRef.current) return;
    userStopRef.current = true;
    clearAutoStop();
    const wavRec = wavRecorderRef.current;
    wavRecorderRef.current = null;
    if (!wavRec) {
      recordingRef.current = false;
      releaseMic();
      setState("idle");
      return;
    }
    void (async () => {
      try {
        const blob = await wavRec.stop();
        const elapsed = Date.now() - startedAtRef.current;
        recordingRef.current = false;
        if (blob.size > 0 && elapsed >= 200) {
          await enqueueChunk(blob, "audio/wav", { final: true });
        } else {
          await partialQueueRef.current.catch(() => undefined);
        }
        if (!partialTextRef.current && (blob.size === 0 || elapsed < 200)) {
          void reportVoiceClient({
            event: "empty_wav",
            bytes: blob.size,
            platform: getMaxPlatform(),
            max_webapp: true,
            mime: "audio/wav",
            elapsed_ms: elapsed,
          });
          setError(t("voiceNoSpeech"));
        }
        releaseMic();
        setState("idle");
      } catch (e) {
        recordingRef.current = false;
        releaseMic();
        setError(e instanceof Error ? e.message : t("voiceStartFailed"));
        setState("idle");
      }
    })();
  }, [clearAutoStop, enqueueChunk, releaseMic]);

  const stopServerRecording = useCallback(() => {
    if (!recordingRef.current) return;
    if (wavRecorderRef.current) {
      stopMaxWavRecording();
      return;
    }
    userStopRef.current = true;
    clearAutoStop();
    const rec = recorderRef.current;
    if (rec && rec.state !== "inactive") {
      const failStop = () => {
        recordingRef.current = false;
        releaseMic();
        setState("idle");
      };
      const doStop = () => {
        try {
          rec.stop();
        } catch {
          failStop();
        }
      };
      try {
        if (rec.state === "recording" && typeof rec.requestData === "function") {
          rec.requestData();
        }
        if (isMaxWebApp()) {
          window.setTimeout(() => {
            try {
              if (rec.state === "recording" && typeof rec.requestData === "function") {
                rec.requestData();
              }
            } catch {
              /* ignore */
            }
            window.setTimeout(doStop, MAX_STOP_FLUSH_MS);
          }, MAX_STOP_FLUSH_MS);
        } else {
          doStop();
        }
      } catch {
        failStop();
      }
      return;
    }
    recordingRef.current = false;
    releaseMic();
    setState("idle");
  }, [clearAutoStop, releaseMic, stopMaxWavRecording]);

  const startMaxWavRecording = useCallback(async () => {
    setError(null);
    userStopRef.current = false;
    partialTextRef.current = false;
    sessionTextRef.current = "";
    partialQueueRef.current = Promise.resolve();
    releaseMic();

    try {
      const wavRec = new MaxWavRecorder();
      await wavRec.start();
      wavRecorderRef.current = wavRec;
      recordingRef.current = true;
      startedAtRef.current = Date.now();
      setState("recording");
      partialTimerRef.current = window.setInterval(() => {
        if (!recordingRef.current) return;
        const chunk = wavRecorderRef.current?.takeChunk() ?? null;
        if (chunk && chunk.size > 0) void enqueueChunk(chunk, "audio/wav");
      }, PARTIAL_CHUNK_MS);
      autoStopTimerRef.current = window.setTimeout(() => {
        if (recordingRef.current) stopMaxWavRecording();
      }, MAX_RECORD_MS);
    } catch (err) {
      releaseMic();
      recordingRef.current = false;
      setState("idle");
      setError(mapVoiceStartError(err));
    }
  }, [enqueueChunk, releaseMic, stopMaxWavRecording]);

  const startServerRecording = useCallback(async () => {
    setError(null);
    userStopRef.current = false;
    chunksRef.current = [];

    if (useWavCapture()) {
      try {
        await startMaxWavRecording();
        return;
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        void reportVoiceClient({
          event: "wav_start_failed",
          platform: getMaxPlatform(),
          max_webapp: true,
          error: message,
        });
        releaseMic();
        /* fallback: MediaRecorder */
      }
    }

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      void reportVoiceClient({
        event: "recorder_unavailable",
        platform: getMaxPlatform(),
        max_webapp: isMaxWebApp(),
        error: "no getUserMedia or MediaRecorder",
      });
      setError(t("voiceUnavailableMax"));
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
        },
      });
      releaseMic();
      streamRef.current = stream;

      const { recorder: rec, mimeType } = createMediaRecorder(stream);
      recorderRef.current = rec;
      recorderMimeRef.current = mimeType;

      rec.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };

      rec.onerror = () => {
        recordingRef.current = false;
        releaseMic();
        setState("idle");
        setError(t("voiceStartFailed"));
      };

      rec.onstop = () => {
        const mime = recorderMimeRef.current;
        const stream = streamRef.current;
        const finalize = () => {
          const chunks = chunksRef.current;
          chunksRef.current = [];
          stream?.getTracks().forEach((track) => track.stop());
          streamRef.current = null;
          recorderRef.current = null;

          if (!userStopRef.current) {
            recordingRef.current = false;
            setState("idle");
            return;
          }

          const resolvedMime = guessRecordingMime(new Blob(chunks, { type: mime }), mime);
          const blob = new Blob(chunks, { type: resolvedMime });
          const elapsed = Date.now() - startedAtRef.current;
          if (blob.size === 0 || elapsed < 200) {
            recordingRef.current = false;
            void reportVoiceClient({
              event: "empty_blob",
              bytes: blob.size,
              platform: getMaxPlatform(),
              max_webapp: isMaxWebApp(),
              mime: resolvedMime,
              elapsed_ms: elapsed,
              error: `chunks=${chunks.length}`,
            });
            setError(t("voiceNoSpeech"));
            setState("idle");
            return;
          }
          void uploadRecording(blob, resolvedMime);
        };

        const delay = blobFinalizeDelayMs();
        if (delay > 0) {
          window.setTimeout(finalize, delay);
        } else {
          finalize();
        }
      };

      recordingRef.current = true;
      startedAtRef.current = Date.now();
      setState("recording");
      const timeslice = useRecorderTimesliceMs();
      if (timeslice != null) {
        rec.start(timeslice);
      } else {
        rec.start();
      }
      autoStopTimerRef.current = window.setTimeout(() => {
        if (recordingRef.current) stopServerRecording();
      }, MAX_RECORD_MS);
    } catch (err) {
      releaseMic();
      recordingRef.current = false;
      setState("idle");
      setError(mapVoiceStartError(err));
    }
  }, [releaseMic, startMaxWavRecording, stopServerRecording, token, uploadRecording]);

  const stopBrowserRecording = useCallback(() => {
    if (!recordingRef.current) return;
    userStopRef.current = true;
    setState("transcribing");
    try {
      recognitionRef.current?.stop();
    } catch {
      finishBrowserSession({ showNoSpeech: true });
    }
  }, [finishBrowserSession]);

  const startBrowserRecording = useCallback(async () => {
    setError(null);
    userStopRef.current = false;
    transcriptRef.current = "";
    partialTextRef.current = false;

    if (navigator.mediaDevices?.getUserMedia) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        releaseMic();
        streamRef.current = stream;
      } catch {
        setError(t("voiceMicDenied"));
        return;
      }
    }

    const SR = getSpeechRecognitionCtor();
    if (!SR) {
      releaseMic();
      void reportVoiceClient({
        event: "browser_stt_unavailable",
        platform: getMaxPlatform(),
        max_webapp: isMaxWebApp(),
      });
      setError(t("voiceUnavailable"));
      return;
    }

    const rec = new SR();
    rec.lang = "ru-RU";
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    recognitionRef.current = rec;
    recordingRef.current = true;
    startedAtRef.current = Date.now();
    setState("recording");
    const committedBeforeRestart = transcriptRef.current.trim();

    rec.onresult = (ev: SpeechRecognitionEvent) => {
      let finalText = "";
      let interim = "";
      for (let i = 0; i < ev.results.length; i++) {
        const piece = ev.results[i][0]?.transcript ?? "";
        if (ev.results[i].isFinal) finalText += piece;
        else interim += piece;
      }
      const finals = [committedBeforeRestart, finalText.trim()].filter(Boolean).join(" ");
      transcriptRef.current = finals;
      const shown = [finals, interim.trim()].filter(Boolean).join(" ");
      if (shown) {
        partialTextRef.current = true;
        onText(shown);
      }
    };

    rec.onerror = (ev: Event) => {
      const code = getRecognitionError(ev);
      const elapsed = Date.now() - startedAtRef.current;

      if (code === "aborted") return;

      recordingRef.current = false;
      releaseMic();
      recognitionRef.current = null;
      setState("idle");

      if (code === "not-allowed" || code === "audio-capture") {
        setError(t("voiceMicDenied"));
        return;
      }

      if (code === "service-not-allowed" || code === "network") {
        void reportVoiceClient({
          event: "browser_stt_error",
          platform: getMaxPlatform(),
          max_webapp: isMaxWebApp(),
          error: code,
          elapsed_ms: elapsed,
        });
        setError(t("voiceUnavailable"));
        return;
      }

      if (code === "no-speech") {
        if (userStopRef.current && elapsed >= 600) {
          setError(t("voiceNoSpeech"));
        }
        return;
      }

      if (elapsed < 400) {
        setError(t("voiceStartFailed"));
        return;
      }

      setError(t("voiceRecognizeFailed"));
    };

    rec.onend = () => {
      if (!userStopRef.current && recordingRef.current) {
        try {
          rec.start();
        } catch {
          finishBrowserSession();
        }
        return;
      }
      finishBrowserSession({ showNoSpeech: userStopRef.current && !partialTextRef.current });
    };

    try {
      rec.start();
    } catch {
      recordingRef.current = false;
      releaseMic();
      recognitionRef.current = null;
      setState("idle");
      setError(t("voiceStartFailed"));
    }
  }, [finishBrowserSession, releaseMic]);

  const start = useCallback(async () => {
    void reportVoiceClient({
      event: "mic_click",
      platform: getMaxPlatform(),
      max_webapp: isMaxWebApp(),
      error: preferServerStt() ? "path=server" : "path=browser",
    });
    if (preferServerStt()) {
      await startServerRecording();
    } else {
      await startBrowserRecording();
    }
  }, [startBrowserRecording, startServerRecording]);

  const stop = useCallback(() => {
    if (preferServerStt()) {
      stopServerRecording();
    } else {
      stopBrowserRecording();
    }
  }, [stopBrowserRecording, stopServerRecording]);

  const toggle = useCallback(() => {
    if (state === "recording") {
      stop();
    } else if (state === "idle") {
      void start();
    }
  }, [state, start, stop]);

  return { state, error, toggle, stop };
}
