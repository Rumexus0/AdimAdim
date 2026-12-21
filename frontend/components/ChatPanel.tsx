"use client";

import { useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Send } from "lucide-react";
import { consumeSSE } from "@/lib/sse";
import { RichMathText } from "./RichMathText";

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

const EMPTY_MESSAGES: ChatMessage[] = [];

export function ChatPanel({
  solutionId,
  initialMessages = EMPTY_MESSAGES,
}: {
  solutionId: string;
  initialMessages?: ChatMessage[];
}) {
  const t = useTranslations("chat");
  const locale = useLocale();
  const [messages, setMessages] = useState<ChatMessage[]>(initialMessages);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    const text = input.trim();
    if (!text || sending) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", content: text }, { role: "assistant", content: "" }]);
    setSending(true);
    try {
      await consumeSSE(
        `/api/solutions/${solutionId}/chat`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: text, lang: locale }),
        },
        (ev) => {
          if (ev.event === "token") {
            const tok = (ev.data as { text?: string }).text || "";
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last && last.role === "assistant") {
                copy[copy.length - 1] = { ...last, content: last.content + tok };
              }
              return copy;
            });
          } else if (ev.event === "error") {
            const err = ev.data as { message_tr?: string; message_en?: string };
            setMessages((prev) => {
              const copy = [...prev];
              copy[copy.length - 1] = {
                role: "assistant",
                content: (locale === "en" ? err.message_en : err.message_tr) || "Hata",
              };
              return copy;
            });
          }
        }
      );
    } catch {
      setMessages((prev) => {
        const copy = [...prev];
        copy[copy.length - 1] = { role: "assistant", content: "Bağlantı hatası. Lütfen tekrar deneyin." };
        return copy;
      });
    } finally {
      setSending(false);
    }
  };

  return (
    <section className="card p-5 space-y-3.5 no-print" aria-label={t("title")}>
      <h2 className="font-display text-lg font-medium tracking-tight">{t("title")}</h2>
      {messages.length === 0 ? (
        <p className="text-sm" style={{ color: "var(--text-muted)" }}>
          {t("empty")}
        </p>
      ) : (
        <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
          {messages.map((m, i) => (
            <div
              key={i}
              data-testid={`chat-msg-${m.role}`}
              className={`rounded-xl px-3.5 py-2.5 text-sm leading-relaxed max-w-[85%] border ${m.role === "user" ? "ml-auto" : ""}`}
              style={{
                borderColor: "var(--border)",
                backgroundColor: m.role === "user" ? "var(--accent-soft)" : "var(--surface-muted)",
              }}
            >
              {m.content ? <RichMathText text={m.content} /> : "..."}
            </div>
          ))}
        </div>
      )}
      <form onSubmit={send} className="flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={t("placeholder")}
          data-testid="chat-input"
          className="input-field min-w-0 flex-1 px-3.5 py-2.5 text-sm"
        />
        <button
          type="submit"
          className="btn-primary text-sm shrink-0 px-3 sm:px-5"
          data-testid="chat-send"
          aria-label={t("send")}
          disabled={sending || !input.trim()}
        >
          <Send className="h-4 w-4" strokeWidth={1.6} />
          <span className="hidden sm:inline">{t("send")}</span>
        </button>
      </form>
    </section>
  );
}
