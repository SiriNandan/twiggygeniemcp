"use client";

import React, {
  FormEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  Code2,
  History,
  MessageSquarePlus,
  Receipt,
  Send,
  Sparkles,
} from "lucide-react";
import {
  CartState,
  ChatSessionSummary,
  OrderPreview,
  OrderState,
  ToolCallTrace,
  UserProfile,
  fetchChatSessionMessages,
  fetchChatSessions,
  formatFriendlyError,
  streamChatTurn,
} from "@/lib/api";
import ChatResultCards from "./ChatResultCards";
import MarkdownText from "./MarkdownText";
import TiffinGenie, { GenieMood } from "./TiffinGenie";
import ToolTrace, { describeToolActivity } from "./ToolTrace";

interface ChatMsg {
  id: string;
  role: "user" | "assistant";
  content: string;
  traces: ToolCallTrace[];
  previewPayload?: OrderPreview;
}

const STARTER_PROMPTS = [
  "Order something spicy under Rs. 300 that arrives in 30 minutes",
  "Get me a comforting light Jain lunch",
  "Find top-rated South Indian tiffin near me",
  "Order 8 paneer biryanis for the office",
];

function extractPreviewFromTraces(
  traces: ToolCallTrace[]
): OrderPreview | undefined {
  for (let i = traces.length - 1; i >= 0; i--) {
    const t = traces[i];
    if (
      t.name === "preview_order" &&
      t.result &&
      typeof t.result.confirmation_id === "string"
    ) {
      return t.result as unknown as OrderPreview;
    }
  }
  return undefined;
}

export default function ChatPanel({
  token,
  user,
  cart,
  busyDishId,
  sessionId,
  onSessionId,
  onCartUpdate,
  onOrderUpdate,
  onOpenRestaurant,
  onMutateDish,
  onOpenOrderPreview,
  onGenieActivityChange,
  externalPrompt,
  onExternalPromptConsumed,
}: {
  token: string;
  user: UserProfile;
  cart: CartState;
  busyDishId: string | null;
  sessionId: string | null;
  onSessionId: (sid: string | null) => void;
  onCartUpdate: (c: CartState) => void;
  onOrderUpdate: (o: OrderState) => void;
  onOpenRestaurant: (restaurantId: string) => void;
  onMutateDish: (opts: {
    dishId: string;
    dishName: string;
    restaurantName?: string;
    quantity: number;
    setQuantity?: boolean;
  }) => Promise<void>;
  onOpenOrderPreview?: (preview: OrderPreview) => void;
  onGenieActivityChange?: (mood: GenieMood | null, text: string | null) => void;
  externalPrompt: string | null;
  onExternalPromptConsumed: () => void;
}) {
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [showDeveloperJson, setShowDeveloperJson] = useState(false);

  // Chat sessions history
  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const hydratedInitialRef = useRef(false);

  const bottomRef = useRef<HTMLDivElement | null>(null);

  const refreshSessions = useCallback(async () => {
    try {
      const res = await fetchChatSessions(token);
      setSessions(res.sessions || []);
      return res.sessions || [];
    } catch {
      return [];
    }
  }, [token]);

  const loadSessionMessages = useCallback(
    async (targetSessionId: string) => {
      setLoadingHistory(true);
      try {
        const res = await fetchChatSessionMessages(token, targetSessionId);
        onSessionId(res.session_id);
        setMessages(
          (res.messages || []).map((m) => {
            const traces = (m.tool_calls || []).map((tc) => ({
              ...tc,
              running: false,
            }));
            return {
              id: m.id,
              role: m.role,
              content: m.content,
              traces,
              previewPayload: extractPreviewFromTraces(traces),
            };
          })
        );
      } catch {
        // Ignore missing session
      } finally {
        setLoadingHistory(false);
      }
    },
    [token, onSessionId]
  );

  // Restore most recent session on mount for returning users
  useEffect(() => {
    hydratedInitialRef.current = false;
    setMessages([]);
  }, [token]);

  useEffect(() => {
    if (hydratedInitialRef.current) return;
    hydratedInitialRef.current = true;
    refreshSessions().then((list) => {
      if (list.length > 0 && !sessionId && !externalPrompt) {
        loadSessionMessages(list[0].id);
      }
    });
  }, [refreshSessions, loadSessionMessages, sessionId, externalPrompt]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    if (externalPrompt && !streaming) {
      sendMessage(externalPrompt);
      onExternalPromptConsumed();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [externalPrompt, streaming]);

  async function sendMessage(text: string) {
    const trimmed = text.trim();
    if (!trimmed || streaming) return;

    const userMsgId = `u-${Date.now()}`;
    const assistantId = `a-${Date.now() + 1}`;
    setInput("");
    setHistoryOpen(false);
    setStreaming(true);
    onGenieActivityChange?.("searching", "Listening to your craving…");

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: trimmed, traces: [] },
      { id: assistantId, role: "assistant", content: "", traces: [] },
    ]);

    try {
      await streamChatTurn({
        token,
        message: trimmed,
        sessionId,
        onSession: (sid) => onSessionId(sid),
        onToolStart: (t) => {
          const traceObj: ToolCallTrace = {
            name: t.name,
            args: t.args,
            running: true,
          };
          const statusLabel = describeToolActivity(
            traceObj,
            user.diet,
            user.allergens
          );
          const mood: GenieMood =
            t.name === "add_to_cart" || t.name === "view_cart"
              ? "cart"
              : t.name === "preview_order"
              ? "preview"
              : t.name === "get_menu" && user.allergens.length > 0
              ? "guardrail"
              : "searching";
          onGenieActivityChange?.(mood, statusLabel);

          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? {
                    ...m,
                    traces: [...m.traces, traceObj],
                  }
                : m
            )
          );
        },
        onToolEnd: (trace) => {
          const maybePreview =
            trace.name === "preview_order" &&
            trace.result &&
            typeof trace.result.confirmation_id === "string"
              ? (trace.result as unknown as OrderPreview)
              : undefined;

          if (maybePreview) {
            onGenieActivityChange?.("preview", "Bill ready for your nod");
          }

          setMessages((prev) =>
            prev.map((m) => {
              if (m.id !== assistantId) return m;
              const idx = m.traces.findIndex(
                (x) => x.running && x.name === trace.name
              );
              const nextTraces = [...m.traces];
              if (idx >= 0) {
                nextTraces[idx] = { ...trace, running: false };
              } else {
                nextTraces.push({ ...trace, running: false });
              }
              return {
                ...m,
                traces: nextTraces,
                previewPayload: maybePreview || m.previewPayload,
              };
            })
          );
        },
        onCartUpdate,
        onOrderUpdate,
        onToken: (delta) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, content: m.content + delta } : m
            )
          );
        },
        onDone: () => {
          refreshSessions();
        },
        onError: (err) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? {
                    ...m,
                    content:
                      m.content ||
                      err,
                  }
                : m
            )
          );
        },
      });
    } catch (err) {
      const friendly = formatFriendlyError(err);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId ? { ...m, content: friendly } : m
        )
      );
    } finally {
      setStreaming(false);
      onGenieActivityChange?.(null, null);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    sendMessage(input);
  }

  function handleStartNewChat() {
    onSessionId(null);
    setMessages([]);
    setHistoryOpen(false);
  }

  return (
    <div className="flex h-[calc(100vh-190px)] min-h-[540px] flex-col rounded-3xl border-2 border-ink/10 bg-semolina/55 shadow-sm">
      {/* Chat Header: Session History + Developer Toggle */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ink/10 bg-cream/85 px-4 py-2.5 rounded-t-3xl">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              if (!historyOpen) refreshSessions();
              setHistoryOpen((v) => !v);
            }}
            aria-expanded={historyOpen}
            className="inline-flex items-center gap-1.5 rounded-xl border border-ink/15 bg-semolina px-3 py-1.5 text-xs font-bold text-ink transition hover:border-chilli"
          >
            <History className="h-3.5 w-3.5 text-chilli" />
            <span>Past Chats</span>
            {sessions.length > 0 && (
              <span className="rounded-full bg-cream px-1.5 py-0.2 text-[10px] tabular-nums text-ink/70">
                {sessions.length}
              </span>
            )}
          </button>

          {messages.length > 0 && (
            <button
              type="button"
              onClick={handleStartNewChat}
              disabled={streaming}
              className="inline-flex items-center gap-1 rounded-xl border border-ink/15 bg-cream px-3 py-1.5 text-xs font-bold text-ink/80 transition hover:border-chilli hover:text-chilli disabled:opacity-45"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" />
              New Chat
            </button>
          )}
        </div>

        <button
          type="button"
          aria-pressed={showDeveloperJson}
          onClick={() => setShowDeveloperJson((v) => !v)}
          title="Toggle raw MCP tool arguments and JSON output"
          className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
            showDeveloperJson
              ? "border-ink bg-ink text-cream"
              : "border-ink/15 bg-cream text-ink/65 hover:text-ink"
          }`}
        >
          <Code2 className="h-3.5 w-3.5" />
          <span>Dev JSON</span>
        </button>
      </div>

      {/* Collapsible Past Sessions Drawer */}
      {historyOpen && (
        <div className="max-h-52 overflow-y-auto border-b border-ink/10 bg-cream px-4 py-3">
          <div className="mb-2 flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-ink/55">
            <span>Saved Conversations</span>
            <button
              type="button"
              onClick={handleStartNewChat}
              className="text-chilli hover:underline"
            >
              + Start Fresh
            </button>
          </div>
          {sessions.length === 0 ? (
            <p className="py-2 text-xs text-ink/60">
              No past conversations yet—tell the Genie what you&apos;re craving!
            </p>
          ) : (
            <div className="space-y-1.5">
              {sessions.map((s) => {
                const isCurrent = s.id === sessionId;
                return (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => {
                      setHistoryOpen(false);
                      loadSessionMessages(s.id);
                    }}
                    className={`flex w-full items-center justify-between gap-3 rounded-xl border px-3 py-2 text-left text-xs transition ${
                      isCurrent
                        ? "border-chilli bg-chilli/10 font-bold text-ink"
                        : "border-ink/10 bg-semolina/45 text-ink/80 hover:border-ink/30"
                    }`}
                  >
                    <span className="truncate">{s.title}</span>
                    <span className="shrink-0 text-[10px] tabular-nums text-ink/55">
                      {new Date(s.updated_at).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Messages Stream */}
      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {loadingHistory ? (
          <div className="flex h-full items-center justify-center text-xs font-bold text-ink/60">
            Restoring your conversation…
          </div>
        ) : messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center px-4 text-center">
            <TiffinGenie
              mood={user.allergens.length > 0 ? "guardrail" : "idle"}
              size="lg"
            />
            <h2 className="mt-4 font-display text-2xl font-extrabold text-ink">
              Tell the genie what you&apos;re craving
            </h2>
            <p className="mt-1.5 max-w-md text-xs leading-relaxed text-ink/70 sm:text-sm">
              Ask in plain words—like <em>“something crispy with chai”</em> or{" "}
              <em>“a quick Jain dinner under Rs. 350”</em>—and every suggestion
              will respect your Safety Shield.
            </p>
            <div className="mt-5 grid w-full max-w-xl gap-2 sm:grid-cols-2">
              {STARTER_PROMPTS.map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => sendMessage(p)}
                  className="rounded-2xl border border-ink/15 bg-cream p-3.5 text-left text-xs font-semibold text-ink/85 shadow-sm transition hover:border-chilli hover:text-chilli"
                >
                  “{p}”
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((m) => (
            <div
              key={m.id}
              className={`flex gap-3 ${
                m.role === "user" ? "justify-end" : "justify-start"
              }`}
            >
              {m.role === "assistant" && (
                <div className="mt-1 hidden shrink-0 sm:block">
                  <TiffinGenie
                    size="sm"
                    mood={
                      m.traces.some((t) => t.running)
                        ? "searching"
                        : m.previewPayload
                        ? "preview"
                        : "idle"
                    }
                  />
                </div>
              )}

              <div
                className={`max-w-[92%] rounded-3xl px-4 py-3.5 text-sm shadow-sm sm:max-w-[84%] ${
                  m.role === "user"
                    ? "bg-chilli font-semibold text-cream"
                    : "border border-ink/12 bg-cream text-ink"
                }`}
              >
                {m.role === "assistant" && (
                  <ToolTrace
                    traces={m.traces}
                    showDeveloperJson={showDeveloperJson}
                    userDiet={user.diet}
                    userAllergens={user.allergens}
                  />
                )}

                {m.role === "user" ? (
                  <div className="whitespace-pre-wrap">{m.content}</div>
                ) : m.content ? (
                  <MarkdownText content={m.content} />
                ) : streaming ? (
                  <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink/60">
                    <Sparkles className="h-3.5 w-3.5 text-turmeric" />
                    Genie is tasting options for you…
                  </div>
                ) : null}

                {/* Rich Restaurant & Dish Cards from tool results */}
                {m.role === "assistant" && (
                  <ChatResultCards
                    traces={m.traces}
                    cart={cart}
                    busyDishId={busyDishId}
                    onOpenRestaurant={onOpenRestaurant}
                    onMutateDish={onMutateDish}
                  />
                )}

                {/* Preview Action Bar */}
                {m.role === "assistant" && m.previewPayload && !streaming && (
                  <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-turmeric/50 bg-turmeric/15 p-3">
                    <div className="text-xs">
                      <div className="font-bold text-ink">
                        Bill Preview Ready · Rs. {m.previewPayload.total_amount}
                      </div>
                      <div className="text-[11px] text-ink/70">
                        {m.previewPayload.requires_high_value_confirm
                          ? "Large order (> Rs. 2,000) — extra confirmation required"
                          : "Nothing is charged until you explicitly confirm"}
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      {onOpenOrderPreview ? (
                        <button
                          type="button"
                          onClick={() => onOpenOrderPreview(m.previewPayload!)}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-curry px-3.5 py-2 text-xs font-bold text-cream shadow-sm transition hover:opacity-95"
                        >
                          <Receipt className="h-3.5 w-3.5" />
                          Review &amp; Confirm Order
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() =>
                            sendMessage(
                              m.previewPayload!.requires_high_value_confirm
                                ? `Yes, I explicitly confirm this high-value order of Rs. ${m.previewPayload!.total_amount}. Please place the order.`
                                : "Yes, confirm and place the order."
                            )
                          }
                          className="rounded-xl bg-curry px-3.5 py-2 text-xs font-bold text-cream hover:opacity-95"
                        >
                          Yes, Place Order
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => sendMessage("Show me cheaper options.")}
                        className="rounded-xl border border-ink/20 bg-cream px-3 py-2 text-xs font-bold text-ink hover:border-chilli"
                      >
                        Cheaper Options
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>

      {/* Composer */}
      <form
        onSubmit={handleSubmit}
        className="flex items-center gap-2 border-t border-ink/10 bg-cream p-3 rounded-b-3xl"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={streaming}
          placeholder="Tell Genie what you're craving, tweak your tiffin ('make it 2'), or ask about spice…"
          className="flex-1 rounded-2xl border-2 border-ink/15 bg-semolina/45 px-4 py-2.5 text-sm text-ink placeholder:text-ink/45 focus:border-chilli focus:bg-cream focus:outline-none"
        />
        <button
          type="submit"
          disabled={streaming || !input.trim()}
          className="inline-flex items-center gap-1.5 rounded-2xl bg-chilli px-4 py-2.5 text-sm font-bold text-cream shadow-sm transition hover:opacity-95 disabled:opacity-40"
        >
          <Send className="h-4 w-4" />
          <span className="hidden sm:inline">Send</span>
        </button>
      </form>
    </div>
  );
}
