import { useEffect, useState } from "react";

type Metrics = {
  total_ndrs: number;
  total_conversations: number;
  rescued: number;
  rto: number;
  opted_out: number;
  handoff_ops: number;
  rescue_rate_pct: number;
  llm_cost_inr: number;
  wa_cost_inr: number;
  total_cost_inr: number;
  cost_per_rescued_inr: number;
};

type ConvSummary = {
  id: string;
  awb: string;
  ndr_id: string;
  brand: string | null;
  reason_code: string;
  cod_amount: number;
  state: string;
  language: string;
  human_takeover: boolean;
  closed_reason: string | null;
  tms_action: string | null;
  tms_status: string | null;
  updated_at: string | null;
};

type ConvDetail = {
  conversation: {
    id: string;
    awb: string;
    ndr_id: string;
    state: string;
    language: string;
    human_takeover: boolean;
    taken_over_by: string | null;
    closed_reason: string | null;
    llm_cost_inr: number;
  };
  ndr: {
    brand: string | null;
    reason_code: string | null;
    courier_remark: string | null;
    cod_amount: number;
    city: string | null;
    pincode: string | null;
  };
  messages: { id: number; direction: string; sender: string; text: string; intent: string | null; created_at: string | null }[];
  tms_writes: { id: number; action: string; status: string; attempts: number; payload: Record<string, unknown>; last_error: string | null; confirmed_at: string | null }[];
};

export default function App() {
  const [tab, setTab] = useState<"console" | "whatsapp">("console");
  const [token, setToken] = useState<string>(() => localStorage.getItem("ops_token") || "");
  const [password, setPassword] = useState("");
  const [loginErr, setLoginErr] = useState("");

  // Console state
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [items, setItems] = useState<ConvSummary[]>([]);
  const [stateFilter, setStateFilter] = useState("");
  const [langFilter, setLangFilter] = useState("");
  const [searchQ, setSearchQ] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ConvDetail | null>(null);
  const [humanReply, setHumanReply] = useState("");

  // WhatsApp-style customer chat state
  const [waAwb, setWaAwb] = useState("");
  const [waKey, setWaKey] = useState("");
  const [waConvId, setWaConvId] = useState<string | null>(null);
  const [waMsgs, setWaMsgs] = useState<{ sender: string; text: string }[]>([]);
  const [waInput, setWaInput] = useState("");
  const [waErr, setWaErr] = useState("");

  async function apiFetch(url: string, opts: RequestInit = {}) {
    const res = await fetch(url, {
      ...opts,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(opts.headers || {}),
      },
    });
    if (res.status === 401) {
      setToken("");
      localStorage.removeItem("ops_token");
      throw new Error("Unauthorized");
    }
    if (!res.ok) {
      const txt = await res.text();
      throw new Error(txt || `HTTP ${res.status}`);
    }
    return res.json();
  }

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setLoginErr("");
    try {
      const res = await fetch("/api/ops/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      });
      if (!res.ok) {
        setLoginErr("Wrong password");
        return;
      }
      const data = await res.json();
      localStorage.setItem("ops_token", data.token);
      setToken(data.token);
      setPassword("");
    } catch {
      setLoginErr("Login failed");
    }
  }

  async function loadConsole() {
    if (!token) return;
    try {
      const m = await apiFetch("/api/ops/metrics");
      setMetrics(m);
      const params = new URLSearchParams();
      if (stateFilter) params.set("state", stateFilter);
      if (langFilter) params.set("language", langFilter);
      if (searchQ) params.set("q", searchQ);
      const list = await apiFetch(`/api/ops/conversations?${params.toString()}`);
      setItems(list.items || []);
    } catch {
      // handled in apiFetch
    }
  }

  async function loadDetail(id: string) {
    setSelectedId(id);
    try {
      const d = await apiFetch(`/api/ops/conversations/${id}`);
      setDetail(d);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    if (token && tab === "console") {
      loadConsole();
    }
  }, [token, tab, stateFilter, langFilter, searchQ]);

  async function toggleTakeover(takeover: boolean) {
    if (!selectedId) return;
    await apiFetch(`/api/ops/conversations/${selectedId}/takeover`, {
      method: "POST",
      body: JSON.stringify({ takeover, actor: "ops-desk" }),
    });
    await loadDetail(selectedId);
    await loadConsole();
  }

  async function sendHumanReply(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedId || !humanReply.trim()) return;
    await apiFetch(`/api/ops/conversations/${selectedId}/reply`, {
      method: "POST",
      body: JSON.stringify({ text: humanReply, actor: "ops-desk" }),
    });
    setHumanReply("");
    await loadDetail(selectedId);
    await loadConsole();
  }

  async function startWaChat(e: React.FormEvent) {
    e.preventDefault();
    setWaErr("");
    try {
      const res = await fetch("/api/chat/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ awb: waAwb.trim(), tms_api_key: waKey.trim() || undefined }),
      });
      if (!res.ok) {
        setWaErr(await res.text());
        return;
      }
      const data = await res.json();
      setWaConvId(data.conversation_id);
      setWaMsgs((data.messages || []).map((m: { text: string }) => ({ sender: "agent", text: m.text })));
    } catch (err) {
      setWaErr(String(err));
    }
  }

  async function sendWaMsg(e: React.FormEvent) {
    e.preventDefault();
    if (!waConvId || !waInput.trim()) return;
    const text = waInput.trim();
    setWaInput("");
    setWaMsgs((prev) => [...prev, { sender: "customer", text }]);
    const res = await fetch(`/api/chat/${waConvId}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await res.json();
    const replies = (data.messages || []).map((m: { text: string }) => ({ sender: "agent", text: m.text }));
    setWaMsgs((prev) => [...prev, ...replies]);
  }

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <header className="bg-slate-900 text-white px-6 py-3 flex items-center justify-between">
        <div className="font-semibold text-base">Dellivery NDR Rescue</div>
        <div className="flex gap-2 text-sm">
          <button
            onClick={() => setTab("console")}
            className={`px-3 py-1 rounded ${tab === "console" ? "bg-emerald-600" : "bg-slate-700"}`}
          >
            Ops Console
          </button>
          <button
            onClick={() => setTab("whatsapp")}
            className={`px-3 py-1 rounded ${tab === "whatsapp" ? "bg-emerald-600" : "bg-slate-700"}`}
          >
            WhatsApp Chat
          </button>
          {token && (
            <button
              onClick={() => {
                localStorage.removeItem("ops_token");
                setToken("");
              }}
              className="px-3 py-1 rounded bg-slate-700 hover:bg-slate-600"
            >
              Logout
            </button>
          )}
        </div>
      </header>

      {tab === "whatsapp" ? (
        <main className="max-w-lg w-full mx-auto my-6 bg-white border border-slate-200 rounded-lg overflow-hidden flex flex-col h-[80vh]">
          <div className="bg-emerald-700 text-white px-4 py-3 text-sm">
            <div className="font-semibold">Dellivery Delivery Support</div>
            <div className="text-emerald-100 text-xs">WhatsApp-style Customer Simulator</div>
          </div>
          {!waConvId ? (
            <form onSubmit={startWaChat} className="p-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">AWB</label>
                <input
                  value={waAwb}
                  onChange={(e) => setWaAwb(e.target.value)}
                  placeholder="DLV..."
                  className="w-full border rounded px-3 py-2 text-sm"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">TMS API Key (optional if set in .env)</label>
                <input
                  value={waKey}
                  onChange={(e) => setWaKey(e.target.value)}
                  placeholder="Bearer key"
                  className="w-full border rounded px-3 py-2 text-sm"
                />
              </div>
              {waErr && <div className="text-red-600 text-xs">{waErr}</div>}
              <button type="submit" className="w-full bg-emerald-600 text-white py-2 rounded text-sm font-medium">
                Start Chat
              </button>
            </form>
          ) : (
            <>
              <div className="flex-1 overflow-y-auto p-4 space-y-2 bg-[#efeae2]">
                {waMsgs.map((m, i) => (
                  <div key={i} className={`flex ${m.sender === "customer" ? "justify-end" : "justify-start"}`}>
                    <div
                      className={`max-w-[80%] px-3 py-2 rounded-lg text-sm whitespace-pre-wrap ${
                        m.sender === "customer" ? "bg-[#d9fdd3] text-slate-900" : "bg-white text-slate-900 border border-slate-200"
                      }`}
                    >
                      {m.text}
                    </div>
                  </div>
                ))}
              </div>
              <form onSubmit={sendWaMsg} className="p-3 bg-slate-100 border-t flex gap-2">
                <input
                  value={waInput}
                  onChange={(e) => setWaInput(e.target.value)}
                  placeholder="Type a message..."
                  className="flex-1 border rounded px-3 py-2 text-sm bg-white"
                />
                <button type="submit" className="bg-emerald-600 text-white px-4 py-2 rounded text-sm font-medium">
                  Send
                </button>
              </form>
            </>
          )}
        </main>
      ) : !token ? (
        <main className="max-w-sm w-full mx-auto mt-16 bg-white p-6 rounded-lg border border-slate-200">
          <h1 className="text-lg font-semibold mb-4">Ops Console Login</h1>
          <form onSubmit={handleLogin} className="space-y-3">
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Ops password"
              className="w-full border rounded px-3 py-2 text-sm"
              required
            />
            {loginErr && <div className="text-red-600 text-xs">{loginErr}</div>}
            <button type="submit" className="w-full bg-slate-900 text-white py-2 rounded text-sm font-medium">
              Sign In
            </button>
          </form>
        </main>
      ) : (
        <main className="p-6 space-y-4 max-w-7xl w-full mx-auto">
          {metrics && (
            <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
              <div className="bg-white p-3 rounded border">
                <div className="text-xs text-slate-500">Conversations</div>
                <div className="text-xl font-semibold">{metrics.total_conversations}</div>
              </div>
              <div className="bg-white p-3 rounded border">
                <div className="text-xs text-slate-500">Rescued</div>
                <div className="text-xl font-semibold text-emerald-700">{metrics.rescued} ({metrics.rescue_rate_pct}%)</div>
              </div>
              <div className="bg-white p-3 rounded border">
                <div className="text-xs text-slate-500">RTO</div>
                <div className="text-xl font-semibold">{metrics.rto}</div>
              </div>
              <div className="bg-white p-3 rounded border">
                <div className="text-xs text-slate-500">Ops Handoff</div>
                <div className="text-xl font-semibold text-amber-700">{metrics.handoff_ops}</div>
              </div>
              <div className="bg-white p-3 rounded border">
                <div className="text-xs text-slate-500">Opt-Outs</div>
                <div className="text-xl font-semibold">{metrics.opted_out}</div>
              </div>
              <div className="bg-white p-3 rounded border">
                <div className="text-xs text-slate-500">₹ / Rescued Shipment</div>
                <div className="text-xl font-semibold text-slate-900">₹{metrics.cost_per_rescued_inr.toFixed(2)}</div>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <section className="lg:col-span-5 bg-white border rounded p-3 flex flex-col h-[70vh]">
              <div className="flex gap-2 mb-3">
                <input
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                  placeholder="Search AWB / Brand"
                  className="border rounded px-2 py-1 text-xs flex-1"
                />
                <select value={stateFilter} onChange={(e) => setStateFilter(e.target.value)} className="border rounded px-2 py-1 text-xs">
                  <option value="">All States</option>
                  <option value="OPEN">OPEN</option>
                  <option value="AWAITING_CONFIRM">AWAITING_CONFIRM</option>
                  <option value="COLLECT_ADDRESS">COLLECT_ADDRESS</option>
                  <option value="HANDOFF_OPS">HANDOFF_OPS</option>
                  <option value="CLOSED_CONFIRMED">CLOSED_CONFIRMED</option>
                  <option value="OPTED_OUT">OPTED_OUT</option>
                </select>
                <select value={langFilter} onChange={(e) => setLangFilter(e.target.value)} className="border rounded px-2 py-1 text-xs">
                  <option value="">All Lang</option>
                  <option value="en">en</option>
                  <option value="hinglish">hinglish</option>
                  <option value="hi">hi</option>
                  <option value="ta">ta</option>
                </select>
                <button onClick={loadConsole} className="border rounded px-2 py-1 text-xs bg-slate-100">
                  Refresh
                </button>
              </div>
              <div className="overflow-y-auto divide-y flex-1">
                {items.map((c) => (
                  <button
                    key={c.id}
                    onClick={() => loadDetail(c.id)}
                    className={`w-full text-left py-2 px-2 hover:bg-slate-50 ${selectedId === c.id ? "bg-slate-100" : ""}`}
                  >
                    <div className="flex justify-between text-xs font-medium">
                      <span>{c.awb} · {c.brand}</span>
                      <span className="px-1.5 py-0.5 rounded bg-slate-200">{c.state}</span>
                    </div>
                    <div className="text-[11px] text-slate-500 flex justify-between mt-0.5">
                      <span>{c.reason_code} · {c.language}</span>
                      <span>{c.tms_action ? `${c.tms_action}:${c.tms_status}` : c.human_takeover ? "TAKEOVER" : ""}</span>
                    </div>
                  </button>
                ))}
              </div>
            </section>

            <section className="lg:col-span-7 bg-white border rounded p-4 flex flex-col h-[70vh]">
              {!detail ? (
                <div className="text-sm text-slate-500 m-auto">Select a conversation to view transcript and TMS timeline.</div>
              ) : (
                <>
                  <div className="flex items-center justify-between border-b pb-2 mb-3">
                    <div>
                      <div className="font-semibold text-sm">{detail.conversation.awb} ({detail.ndr.brand}) — ₹{detail.ndr.cod_amount}</div>
                      <div className="text-xs text-slate-500">
                        State: {detail.conversation.state} · Lang: {detail.conversation.language} · {detail.ndr.city} ({detail.ndr.pincode})
                      </div>
                    </div>
                    <button
                      onClick={() => toggleTakeover(!detail.conversation.human_takeover)}
                      className={`px-3 py-1 rounded text-xs font-medium ${
                        detail.conversation.human_takeover ? "bg-amber-600 text-white" : "bg-slate-800 text-white"
                      }`}
                    >
                      {detail.conversation.human_takeover ? "Release Takeover" : "Take Over"}
                    </button>
                  </div>

                  <div className="flex-1 overflow-y-auto space-y-2 pr-1">
                    {detail.messages.map((m) => (
                      <div key={m.id} className={`flex ${m.direction === "in" ? "justify-start" : "justify-end"}`}>
                        <div
                          className={`max-w-[80%] px-3 py-2 rounded text-xs ${
                            m.direction === "in"
                              ? "bg-slate-100 text-slate-900"
                              : m.sender === "human"
                              ? "bg-amber-100 text-slate-900"
                              : "bg-emerald-100 text-slate-900"
                          }`}
                        >
                          <div className="font-semibold text-[10px] uppercase text-slate-500 mb-0.5">{m.sender}</div>
                          {m.text}
                        </div>
                      </div>
                    ))}
                    {detail.tms_writes.length > 0 && (
                      <div className="border-t pt-2 mt-3">
                        <div className="text-xs font-semibold mb-1">TMS Write Timeline</div>
                        {detail.tms_writes.map((w) => (
                          <div key={w.id} className="text-[11px] bg-slate-50 border rounded p-2 mb-1">
                            <span className="font-medium">{w.action}</span> — <span className="uppercase">{w.status}</span> (attempts: {w.attempts})
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <form onSubmit={sendHumanReply} className="border-t pt-2 mt-2 flex gap-2">
                    <input
                      value={humanReply}
                      onChange={(e) => setHumanReply(e.target.value)}
                      placeholder="Send human ops reply (auto-enables takeover)..."
                      className="flex-1 border rounded px-3 py-1.5 text-xs"
                    />
                    <button type="submit" className="bg-slate-900 text-white px-3 py-1.5 rounded text-xs">
                      Send Reply
                    </button>
                  </form>
                </>
              )}
            </section>
          </div>
        </main>
      )}
    </div>
  );
}
