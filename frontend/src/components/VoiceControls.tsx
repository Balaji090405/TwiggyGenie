"use client";

import { useEffect, useRef, useState } from "react";
import { Mic, MicOff, Volume2, VolumeX } from "lucide-react";

interface SpeechRecognitionResultEventLike {
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      0: { transcript: string };
    };
  };
}

interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((ev: SpeechRecognitionResultEventLike) => void) | null;
  onerror: ((ev: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

interface VoiceControlsProps {
  onTranscriptChange: (text: string) => void;
  ttsEnabled: boolean;
  onToggleTts: () => void;
  onError: (msg: string) => void;
  disabled?: boolean;
}

export function VoiceControls({
  onTranscriptChange,
  ttsEnabled,
  onToggleTts,
  onError,
  disabled = false,
}: VoiceControlsProps) {
  const [recording, setRecording] = useState(false);
  const [supported] = useState<boolean>(() => {
    if (typeof window === "undefined") return true;
    const win = window as unknown as {
      SpeechRecognition?: SpeechRecognitionCtor;
      webkitSpeechRecognition?: SpeechRecognitionCtor;
    };
    return Boolean(win.SpeechRecognition || win.webkitSpeechRecognition);
  });
  const recRef = useRef<SpeechRecognitionLike | null>(null);

  useEffect(() => {
    return () => {
      try {
        recRef.current?.stop();
      } catch {
        // Ignore cleanup stop errors.
      }
    };
  }, []);

  const toggleRecording = () => {
    if (disabled) return;
    if (recording) {
      recRef.current?.stop();
      setRecording(false);
      return;
    }

    const win = window as unknown as {
      SpeechRecognition?: SpeechRecognitionCtor;
      webkitSpeechRecognition?: SpeechRecognitionCtor;
    };
    const Ctor = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!Ctor) {
      onError("Voice recognition is unavailable in this browser. Please type your request.");
      return;
    }

    try {
      const rec = new Ctor();
      rec.lang = "en-IN";
      rec.continuous = false;
      rec.interimResults = true;
      rec.onresult = (ev) => {
        let transcript = "";
        for (let i = 0; i < ev.results.length; i++) {
          transcript += ev.results[i][0].transcript;
        }
        // Always place into editable input so user can verify/correct before sending.
        onTranscriptChange(transcript.trim());
      };
      rec.onerror = (ev) => {
        setRecording(false);
        if (ev.error === "not-allowed") {
          onError("Microphone permission denied. Allow microphone access or type instead.");
        } else {
          onError(`Voice transcription error: ${ev.error}. Please edit or type your message.`);
        }
      };
      rec.onend = () => setRecording(false);
      recRef.current = rec;
      rec.start();
      setRecording(true);
    } catch {
      setRecording(false);
      onError("Could not start microphone recording. Use text chat as fallback.");
    }
  };

  return (
    <div className="flex items-center gap-1.5">
      <button
        type="button"
        onClick={toggleRecording}
        disabled={disabled}
        title={
          !supported
            ? "Voice input unavailable in this browser"
            : recording
              ? "Stop voice recording"
              : "Start voice input (en-IN / Hinglish)"
        }
        aria-label={recording ? "Stop voice recording" : "Start voice recording"}
        className={`inline-flex h-10 w-10 items-center justify-center rounded-2xl border transition ${
          recording
            ? "animate-pulse border-rose-500 bg-rose-500 text-white shadow-sm"
            : supported
              ? "border-border bg-background text-muted hover:border-brand hover:text-brand"
              : "border-border bg-surface-muted text-muted/50"
        }`}
      >
        {recording ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
      </button>

      <button
        type="button"
        onClick={onToggleTts}
        title={ttsEnabled ? "Mute spoken Genie replies" : "Read Genie replies aloud"}
        aria-label={ttsEnabled ? "Mute spoken replies" : "Enable spoken replies"}
        className={`inline-flex h-10 w-10 items-center justify-center rounded-2xl border transition ${
          ttsEnabled
            ? "border-brand bg-brand-soft text-brand"
            : "border-border bg-background text-muted hover:text-foreground"
        }`}
      >
        {ttsEnabled ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
      </button>
    </div>
  );
}

export function speakText(text: string): void {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  try {
    window.speechSynthesis.cancel();
    const plain = text.replace(/\*\*/g, "").replace(/[⚠️✅]/g, "");
    const utter = new SpeechSynthesisUtterance(plain.slice(0, 320));
    utter.lang = "en-IN";
    utter.rate = 1.05;
    window.speechSynthesis.speak(utter);
  } catch {
    // Ignore browser speech synthesis failures.
  }
}
