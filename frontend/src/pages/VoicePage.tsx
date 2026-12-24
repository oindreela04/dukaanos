import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Loader2,
  Mic,
  Plus,
  RefreshCw,
  Send,
  Square,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { api } from "../lib/api";
import { formatINR } from "../lib/format";
import { useAuth } from "../context/AuthContext";
import { Badge, Button, Card, PageHeader } from "../components/UI";
import type { ConversationMessage, PendingAction, VoiceTurnResponse } from "../types";

const EXAMPLES = [
  { label: "বাংলা: রাহুল ৫০০ বিক্রি, ২০০ জমা", text: "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।" },
  { label: "বাংলা: রাহুলের বাকি কত?", text: "রাহুলের কাছে কত টাকা বাকি?" },
  { label: "हिन्दी: आज की बिक्री", text: "आज की बिक्री कितनी हुई?" },
  { label: "English: Cash sale", text: "Sold 2 packets of rice for 100 rupees" },
  { label: "বাংলা: বিদ্যুৎ বিল খরচ", text: "বিদ্যুৎ বিল ১২০০ টাকা খরচ হয়েছে" },
];

const CONV_KEY = "dukaanos_active_conv";

export default function VoicePage() {
  const { system, shop } = useAuth();
  const [language, setLanguage] = useState<"auto" | "bn-IN" | "hi-IN" | "en-IN">("auto");
  const [speakReplies, setSpeakReplies] = useState(true);
  const [convId, setConvId] = useState<number | null>(() => {
    const saved = localStorage.getItem(CONV_KEY);
    return saved ? Number(saved) : null;
  });
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [inputText, setInputText] = useState("");

  // Recording state
  const [recording, setRecording] = useState(false);
  const [recSeconds, setRecSeconds] = useState(0);
  const [level, setLevel] = useState(0);
  const [processing, setProcessing] = useState(false);
  const [errorBanner, setErrorBanner] = useState<{ message: string; retry?: () => void } | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<number | null>(null);
  const rafRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  // Load existing conversation if present
  useEffect(() => {
    if (!convId) return;
    api
      .getConversation(convId)
      .then((c) => {
        setMessages(c.messages);
        setPending(c.pending_action);
      })
      .catch(() => {
        localStorage.removeItem(CONV_KEY);
        setConvId(null);
      });
  }, [convId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, processing, pending]);

  const playBase64Audio = (b64: string, mime = "audio/wav") => {
    try {
      const audio = new Audio(`data:${mime};base64,${b64}`);
      audio.play().catch(() => {});
    } catch {
      // ignore autoplay blocks
    }
  };

  const applyResponse = (res: VoiceTurnResponse, fallbackUserText?: string) => {
    setConvId(res.conversation_id);
    localStorage.setItem(CONV_KEY, String(res.conversation_id));
    setPending(res.pending_action);

    const now = new Date().toISOString();
    const userText = res.transcript || fallbackUserText || "(voice recording)";
    setMessages((prev) => [
      ...prev,
      {
        id: Date.now(),
        role: "user",
        text: userText,
        language: res.language,
        intent: null,
        status: null,
        result: null,
        created_at: now,
      },
      {
        id: res.message_id || Date.now() + 1,
        role: "assistant",
        text: res.reply_text,
        language: res.language,
        intent: res.intent,
        status: res.status,
        result: res.result,
        created_at: now,
        audio_base64: res.audio_base64,
        pending_action: res.pending_action,
      },
    ]);

    if (res.audio_base64 && speakReplies) {
      playBase64Audio(res.audio_base64, res.audio_mime);
    }
    if (res.status === "error" && res.error) {
      setErrorBanner({ message: res.error.message });
    } else {
      setErrorBanner(null);
    }
  };

  const sendTurn = async (opts: { text?: string; blob?: Blob; requestId?: string }) => {
    const reqId = opts.requestId || crypto.randomUUID();
    setProcessing(true);
    setErrorBanner(null);
    const fd = new FormData();
    fd.append("client_request_id", reqId);
    if (convId) fd.append("conversation_id", String(convId));
    fd.append("language", language);
    fd.append("speak", String(speakReplies));
    if (opts.blob) {
      const ext = opts.blob.type.includes("mp4") ? "m4a" : opts.blob.type.includes("ogg") ? "ogg" : "webm";
      fd.append("audio", opts.blob, `voice.${ext}`);
    } else if (opts.text) {
      fd.append("text", opts.text);
    }
    try {
      const res = await api.voiceTurn(fd);
      applyResponse(res, opts.text);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Voice request failed";
      setErrorBanner({
        message: msg,
        retry: () => sendTurn({ ...opts, requestId: reqId }),
      });
    } finally {
      setProcessing(false);
    }
  };

  const handleConfirm = async (decision: "confirm" | "cancel") => {
    if (!convId) return;
    setProcessing(true);
    setErrorBanner(null);
    try {
      const res = await api.voiceConfirm({
        conversation_id: convId,
        decision,
        client_request_id: crypto.randomUUID(),
        speak: speakReplies,
      });
      applyResponse(res, decision === "confirm" ? "Confirmed" : "Cancelled");
    } catch (err) {
      setErrorBanner({ message: err instanceof Error ? err.message : "Confirmation failed" });
    } finally {
      setProcessing(false);
    }
  };

  const stopRecording = () => {
    if (timerRef.current) clearInterval(timerRef.current);
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    setLevel(0);
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
    streamRef.current?.getTracks().forEach((t) => t.stop());
    audioCtxRef.current?.close().catch(() => {});
    setRecording(false);
  };

  const startRecording = async () => {
    setErrorBanner(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setErrorBanner({ message: "Microphone access is not available in this browser. Use typed input below." });
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      // Live audio level meter
      const ctx = new AudioContext();
      audioCtxRef.current = ctx;
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      const data = new Uint8Array(analyser.frequencyBinCount);
      const tick = () => {
        analyser.getByteFrequencyData(data);
        const avg = data.reduce((a, b) => a + b, 0) / data.length;
        setLevel(Math.min(100, Math.round((avg / 128) * 100)));
        rafRef.current = requestAnimationFrame(tick);
      };
      tick();

      const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/mp4")
        ? "audio/mp4"
        : "";
      const recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      recorderRef.current = recorder;
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        if (blob.size > 200) {
          sendTurn({ blob });
        }
      };

      recorder.start();
      setRecording(true);
      setRecSeconds(0);
      timerRef.current = window.setInterval(() => {
        setRecSeconds((s) => {
          if (s >= 29) {
            stopRecording();
            return 30;
          }
          return s + 1;
        });
      }, 1000);
    } catch {
      setErrorBanner({ message: "Microphone permission denied. Allow microphone access or type your command below." });
    }
  };

  const handleTextSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const t = inputText.trim();
    if (!t || processing) return;
    setInputText("");
    sendTurn({ text: t });
  };

  const newConversation = () => {
    localStorage.removeItem(CONV_KEY);
    setConvId(null);
    setMessages([]);
    setPending(null);
    setErrorBanner(null);
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Voice Business Assistant"
        subtitle={`Speak in বাংলা, हिन्दी, or English — ${shop?.name || "DukaanOS"} handles billing, udhaar, stock, expenses & reports.`}
        right={
          <div className="flex items-center gap-2">
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value as typeof language)}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
              aria-label="Language"
            >
              <option value="auto">Auto Detect</option>
              <option value="bn-IN">বাংলা (Bengali)</option>
              <option value="hi-IN">हिन्दी (Hindi)</option>
              <option value="en-IN">English</option>
            </select>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setSpeakReplies((v) => !v)}
              title="Toggle spoken replies"
            >
              {speakReplies ? <Volume2 className="w-4 h-4 text-emerald-600" /> : <VolumeX className="w-4 h-4" />}
              <span className="hidden sm:inline">{speakReplies ? "Voice On" : "Muted"}</span>
            </Button>
            <Button variant="ghost" size="sm" onClick={newConversation}>
              <Plus className="w-4 h-4" /> New
            </Button>
          </div>
        }
      />

      {system && !system.sarvam_configured && (
        <div className="rounded-2xl bg-amber-50 border border-amber-200 p-4 flex items-start gap-3 text-sm text-amber-900">
          <AlertCircle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold">Sarvam AI is not configured on the backend</p>
            <p className="text-xs text-amber-800 mt-0.5">
              Set <code className="px-1 py-0.5 rounded bg-amber-100">SARVAM_API_KEY</code> in{" "}
              <code className="px-1 py-0.5 rounded bg-amber-100">backend/.env</code> and restart FastAPI to enable live
              Saaras STT, sarvam-105b reasoning, and Bulbul TTS. All manual pages work without it.
            </p>
          </div>
        </div>
      )}

      {/* Hero Microphone Control Card */}
      <Card className="p-6 bg-gradient-to-b from-white to-emerald-50/40 border-emerald-200/70">
        <div className="flex flex-col items-center text-center">
          <div className="relative flex items-center justify-center my-2">
            {recording && (
              <motion.span
                animate={{ scale: [1, 1.35 + level / 160, 1], opacity: [0.45, 0.12, 0.45] }}
                transition={{ repeat: Infinity, duration: 1.2 }}
                className="absolute w-28 h-28 rounded-full bg-emerald-400"
              />
            )}
            <button
              type="button"
              disabled={processing}
              onClick={recording ? stopRecording : startRecording}
              className={`relative z-10 w-24 h-24 rounded-full flex items-center justify-center text-white shadow-xl transition-all active:scale-95 cursor-pointer disabled:opacity-60 ${
                recording
                  ? "bg-rose-600 shadow-rose-600/35 hover:bg-rose-700"
                  : "bg-gradient-to-br from-emerald-500 to-teal-600 shadow-emerald-600/35 hover:from-emerald-600 hover:to-teal-700"
              }`}
              aria-label={recording ? "Stop recording" : "Start recording"}
            >
              {processing ? (
                <Loader2 className="w-9 h-9 animate-spin" />
              ) : recording ? (
                <Square className="w-8 h-8 fill-white" />
              ) : (
                <Mic className="w-10 h-10" />
              )}
            </button>
          </div>

          <p className="text-sm font-semibold text-slate-900 mt-3">
            {processing
              ? "Listening, understanding & updating shop ledger…"
              : recording
              ? `Recording… ${recSeconds}s / 30s (Tap to stop)`
              : "Tap the microphone & speak naturally"}
          </p>

          {recording && (
            <div className="w-48 h-2 bg-slate-200 rounded-full overflow-hidden mt-2">
              <div
                className="h-full bg-emerald-500 transition-all duration-75"
                style={{ width: `${Math.max(8, level)}%` }}
              />
            </div>
          )}

          {/* Tappable Example Chips */}
          <div className="flex flex-wrap justify-center gap-2 mt-5 max-w-2xl">
            {EXAMPLES.map((ex) => (
              <button
                key={ex.label}
                type="button"
                onClick={() => setInputText(ex.text)}
                className="text-xs px-3 py-1.5 rounded-full bg-white border border-slate-200 text-slate-700 hover:border-emerald-400 hover:text-emerald-800 hover:bg-emerald-50/50 transition cursor-pointer"
              >
                {ex.label}
              </button>
            ))}
          </div>
        </div>
      </Card>

      {errorBanner && (
        <div className="rounded-xl bg-rose-50 border border-rose-200 p-3.5 flex items-center justify-between gap-3 text-sm text-rose-800">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{errorBanner.message}</span>
          </div>
          {errorBanner.retry && (
            <Button size="sm" variant="ghost" onClick={errorBanner.retry}>
              <RefreshCw className="w-3.5 h-3.5" /> Retry
            </Button>
          )}
        </div>
      )}

      {/* Conversation Transcript */}
      <Card className="p-4 sm:p-5 space-y-4 min-h-[260px] max-h-[520px] overflow-y-auto">
        {messages.length === 0 ? (
          <div className="text-center py-12 text-slate-400 text-sm">
            Your conversation transcript and real database confirmations will appear here.
          </div>
        ) : (
          messages.map((m) => (
            <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-[88%] sm:max-w-[78%] rounded-2xl px-4 py-3 text-sm ${
                  m.role === "user"
                    ? "bg-[#0F172A] text-white rounded-br-sm"
                    : "bg-slate-50 border border-slate-200/90 text-slate-900 rounded-bl-sm"
                }`}
              >
                <p className="leading-relaxed whitespace-pre-wrap">{m.text}</p>

                {m.role === "assistant" && (
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    {m.intent && <Badge tone="teal">{m.intent}</Badge>}
                    {m.status === "completed" && (
                      <Badge tone="emerald">
                        <CheckCircle2 className="w-3 h-3 mr-1" /> Saved
                      </Badge>
                    )}
                    {m.audio_base64 && (
                      <button
                        type="button"
                        onClick={() => playBase64Audio(m.audio_base64!)}
                        className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700 hover:underline cursor-pointer"
                      >
                        <Volume2 className="w-3.5 h-3.5" /> Play audio
                      </button>
                    )}
                  </div>
                )}

                {/* Structured DB Result Card */}
                {m.role === "assistant" && m.result && <ResultSummaryCard result={m.result} />}
              </div>
            </div>
          ))
        )}

        {/* Active Confirmation Card */}
        {pending && (
          <div className="rounded-2xl bg-amber-50 border border-amber-300 p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-bold uppercase tracking-wider text-amber-800">Confirmation Required</p>
              <Badge tone="amber">{pending.intent}</Badge>
            </div>
            <p className="text-sm font-medium text-slate-900">{pending.summary}</p>
            {pending.reasons.length > 0 && (
              <ul className="text-xs text-amber-900 list-disc pl-4 space-y-0.5">
                {pending.reasons.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            )}
            <div className="flex gap-2 pt-1">
              <Button size="sm" onClick={() => handleConfirm("confirm")} loading={processing}>
                <Check className="w-4 h-4" /> Confirm &amp; Save
              </Button>
              <Button size="sm" variant="ghost" onClick={() => handleConfirm("cancel")} disabled={processing}>
                <X className="w-4 h-4" /> Cancel
              </Button>
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </Card>

      {/* Typed Fallback Input */}
      <form onSubmit={handleTextSubmit} className="flex gap-2">
        <input
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder="Type in বাংলা, हिन्दी, or English as a fallback…"
          className="flex-1 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
        />
        <Button type="submit" loading={processing} size="lg">
          <Send className="w-4 h-4" /> Send
        </Button>
      </form>
    </div>
  );
}

function ResultSummaryCard({ result }: { result: Record<string, unknown> }) {
  const sale = result.sale as Record<string, unknown> | undefined;
  const payment = result.payment as Record<string, unknown> | undefined;
  const expense = result.expense as Record<string, unknown> | undefined;
  const report = result.report as Record<string, unknown> | undefined;
  const customer = result.customer as Record<string, unknown> | undefined;

  if (sale) {
    return (
      <div className="mt-3 rounded-xl bg-white border border-emerald-200 p-3 text-xs space-y-1.5">
        <div className="flex justify-between font-semibold text-slate-900">
          <span>{String(sale.invoice_no || "Sale")}</span>
          <span>{formatINR(String(sale.total))}</span>
        </div>
        <div className="grid grid-cols-3 gap-2 text-slate-600">
          <div>Paid: <strong>{formatINR(String(sale.amount_paid))}</strong></div>
          <div>Due: <strong className="text-amber-700">{formatINR(String(sale.due))}</strong></div>
          {sale.customer_outstanding_after !== null && sale.customer_outstanding_after !== undefined && (
            <div>Balance: <strong className="text-rose-700">{formatINR(String(sale.customer_outstanding_after))}</strong></div>
          )}
        </div>
        <div className="pt-1 flex gap-3">
          <Link to={`/sales/${sale.id}/receipt`} className="text-emerald-700 font-medium hover:underline">
            View Receipt →
          </Link>
          {Boolean(sale.customer_id) && (
            <Link to="/ledger" className="text-teal-700 font-medium hover:underline">
              Open Ledger →
            </Link>
          )}
        </div>
      </div>
    );
  }
  if (payment) {
    return (
      <div className="mt-3 rounded-xl bg-white border border-teal-200 p-3 text-xs flex justify-between">
        <span>Payment from <strong>{String(payment.customer_name)}</strong></span>
        <span className="font-semibold text-teal-700">{formatINR(String(payment.amount))}</span>
      </div>
    );
  }
  if (expense) {
    return (
      <div className="mt-3 rounded-xl bg-white border border-rose-200 p-3 text-xs flex justify-between">
        <span>Expense ({String(expense.category)})</span>
        <span className="font-semibold text-rose-700">{formatINR(String(expense.amount))}</span>
      </div>
    );
  }
  if (report) {
    return (
      <div className="mt-3 rounded-xl bg-white border border-slate-200 p-3 text-xs grid grid-cols-2 gap-2">
        <div>Revenue: <strong>{formatINR(String(report.revenue))}</strong></div>
        <div>Cash: <strong>{formatINR(String(report.cash_received))}</strong></div>
        <div>Expenses: <strong>{formatINR(String(report.expenses))}</strong></div>
        <div>Est. Profit: <strong className="text-emerald-700">{formatINR(String(report.estimated_gross_profit))}</strong></div>
      </div>
    );
  }
  if (customer && result.outstanding !== undefined) {
    return (
      <div className="mt-3 rounded-xl bg-white border border-amber-200 p-3 text-xs flex justify-between">
        <span>{String(customer.name)} outstanding</span>
        <span className="font-bold text-amber-800">{formatINR(String(result.outstanding))}</span>
      </div>
    );
  }
  return null;
}
