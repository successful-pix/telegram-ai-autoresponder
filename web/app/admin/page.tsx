import Link from "next/link";
import { Activity, Bot, MessagesSquare, SlidersHorizontal, Power, Users, Bell, ShieldCheck } from "lucide-react";
import RealtimeRefresh from "./realtime-refresh";
import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";
import { saveSettings, setBotEnabled, saveContactSettings, signOut } from "./actions";

export const dynamic = "force-dynamic";

export default async function Admin({ searchParams }: { searchParams: Promise<{ saved?: string; save_error?: string }> }) {
  const params = await searchParams;
  const supabase = await createClient();
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect("/login");

  if (user.app_metadata?.role !== "admin") {
    return (
      <main className="wrap">
        <RealtimeRefresh />
        <div className="card" style={{ maxWidth: 650, margin: "90px auto" }}>
          <div className="eyebrow">Access restricted</div>
          <h1>Admin role required</h1>
          <p className="muted">
            In Supabase Authentication, open this user and set app_metadata to
            {"{ \"role\": \"admin\" }"}. Then sign out and sign in again.
          </p>
          <form action={signOut}><button className="btn secondary">Sign out</button></form>
        </div>
      </main>
    );
  }

  const [{ data: settings }, { data: status }, { data: conversations, count }, { data: contactSettings }, { data: notifications }, { data: summaries }] = await Promise.all([
    supabase.from("bot_settings").select("*").eq("id", 1).maybeSingle(),
    supabase.from("bot_status").select("*").eq("id", 1).maybeSingle(),
    supabase.from("conversations").select("id,telegram_user_id,display_name,username,last_message_at", { count: "exact" }).order("last_message_at", { ascending: false }).limit(100),
    supabase.from("contact_settings").select("*"),
    supabase.from("notification_events").select("*").order("created_at", { ascending: false }).limit(10),
    supabase.from("conversation_summaries").select("telegram_user_id,summary,updated_at"),
  ]);
  const settingsByUser = new Map((contactSettings ?? []).map((item) => [item.telegram_user_id, item]));
  const summaryByUser = new Map((summaries ?? []).map((item) => [item.telegram_user_id, item]));

  const online = !!status?.last_seen_at && Date.now() - new Date(status.last_seen_at).getTime() < 120000;
  const enabled = !!settings?.enabled;

  return (
    <main className="wrap">
      <RealtimeRefresh />
      {params.saved === "contact" && <div className="notice">Contact settings saved successfully.</div>}
      {params.save_error && <div className="notice danger">Could not save contact settings: {params.save_error}</div>}
      <nav className="nav">
        <Link className="brand brand-lockup" href="/"><span className="brand-mark"><Bot size={20}/></span> TELEGRAM<span>·</span>ASSISTANT</Link>
        <div className="row">
          <span className="small">{user.email}</span>
          <form action={signOut}><button className="btn secondary">Sign out</button></form>
        </div>
      </nav>

      <div className="row" style={{ margin: "35px 0 20px" }}>
        <div>
          <div className="eyebrow">Control room</div>
          <h1 style={{ margin: "8px 0" }}>Bot dashboard</h1>
          <p className="muted">Monitor and control your Telegram assistant.</p>
        </div>
        <span className="pill">{online ? "WORKER CONNECTED" : "WORKER NOT REPORTING"}</span>
      </div>

      <div className="dash">
        <aside className="side">
          <a className="active" href="#overview"><Activity size={16}/> Overview</a>
          <a href="#settings"><SlidersHorizontal size={16}/> AI settings</a>
          <a href="#conversations"><MessagesSquare size={16}/> Conversations</a>
        </aside>

        <section>
          <div id="overview" className="stats">
            <article className="card">
              <div className="muted">Worker connection</div>
              <div className="stat" style={{ fontSize: 23, color: online ? "var(--green)" : "#ffb1a8" }}>
                {online ? "Connected" : "Not reporting"}
              </div>
              <p className="small">
                {status?.last_seen_at ? "Last heartbeat: " + new Date(status.last_seen_at).toLocaleString() : "No heartbeat received yet"}
              </p>
            </article>
            <article className="card">
              <div className="muted">Conversations</div>
              <div className="stat">{count ?? 0}</div>
              <p className="small">Saved Telegram contacts</p>
            </article>
            <article className="card">
              <div className="muted">Automatic replies</div>
              <div className="stat" style={{ fontSize: 23 }}>{enabled ? "ON" : "OFF"}</div>
              <p className="small">Current dashboard setting</p>
            </article>
          </div>

          <article className="card" style={{ marginTop: 16 }}>
            <div className="row">
              <div>
                <h3><Power size={18} style={{ verticalAlign: "middle", marginRight: 8, color: "var(--green)" }}/>Automatic reply control</h3>
                <p className="small">Turn automatic Telegram replies on or off.</p>
              </div>
              <span className="pill">{enabled ? "ON" : "OFF"}</span>
            </div>
            <div className="row" style={{ justifyContent: "flex-start", marginTop: 14 }}>
              <form action={setBotEnabled}>
                <input type="hidden" name="enabled" value="false" />
                <button className="btn secondary" disabled={!enabled}>Turn OFF</button>
              </form>
              <form action={setBotEnabled}>
                <input type="hidden" name="enabled" value="true" />
                <button className="btn" disabled={enabled}>Turn ON</button>
              </form>
            </div>
            <p className="small" style={{ marginTop: 14 }}>
              The worker checks dashboard commands every few seconds. Turning OFF also cancels replies waiting to be sent.
            </p>
          </article>

          <article className="card" id="settings" style={{ marginTop: 16 }}>
            <h3><SlidersHorizontal size={18} style={{ verticalAlign: "middle", marginRight: 8, color: "var(--green)" }}/>AI settings</h3>
            <p className="small">Gemini is the primary reply engine. OpenAI is used automatically if Gemini is unavailable. Dashboard instructions are included in every Gemini and OpenAI reply.</p>
            <div className="field">
              <label>Active AI provider</label>
              <input value="Gemini primary · OpenAI automatic fallback" readOnly />
            </div>
            <div className="field">
              <label>Model variable</label>
              <input value="GEMINI_MODEL (primary) · OPENAI_MODEL (fallback)" readOnly />
            </div>
            <form action={saveSettings}>
              <div className="field">
                <label>Additional system instructions</label>
                <textarea name="system_prompt" defaultValue={settings?.system_prompt ?? ""} />
              </div>
              <div className="field">
                <label>Language behaviour</label>
                <select name="language_mode" defaultValue={settings?.language_mode ?? "auto"}>
                  <option value="auto">Automatically match incoming language</option>
                  <option value="english">English only</option>
                </select>
              </div>
              <label style={{ display: "flex", gap: 10, alignItems: "center", margin: "16px 0" }}>
                <input type="checkbox" name="voice_enabled" defaultChecked={settings?.voice_enabled} />
                Enable voice replies
              </label>
              <button className="btn">Save AI settings</button>
            </form>
          </article>

          <article className="card" id="conversations" style={{ marginTop: 16 }}>
            <h3><Users size={18} style={{ verticalAlign: "middle", marginRight: 8, color: "var(--green)" }}/>Recent conversations</h3>
            <p className="small">Saved Telegram contacts. Choose exactly which contacts receive AI replies or enable human takeover for selected people. Up to 100 recent contacts are shown.</p>
            <div style={{ overflowX: "auto" }}>
              <table className="table">
                <thead><tr><th>Contact</th><th>Telegram ID</th><th>Last message</th></tr></thead>
                <tbody>
                  {(conversations ?? []).map((c) => (
                    <tr key={c.id}>
                      <td>{c.display_name || c.username || "Telegram user"}</td>
                      <td>{c.telegram_user_id}</td>
                      <td>{c.last_message_at ? new Date(c.last_message_at).toLocaleString() : "—"}</td>
                    </tr>
                  ))}
                  {(!conversations || conversations.length === 0) && (
                    <tr><td colSpan={3} className="muted">No conversations have synced yet.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </article>

          <article className="card" style={{ marginTop: 16 }}>
            <h3><ShieldCheck size={18} style={{ verticalAlign: "middle", marginRight: 8, color: "var(--green)" }}/>Contact intelligence & human takeover</h3>
            <p className="small">Choose a personality for each Telegram contact. Turn on human takeover to stop automatic replies to that person until you turn it off.</p>
            {(conversations ?? []).map((contact) => {
              const profile = settingsByUser.get(contact.telegram_user_id);
              const summary = summaryByUser.get(contact.telegram_user_id);
              return (
                <form action={saveContactSettings} key={contact.id} className="card" style={{ marginTop: 12, background: "rgba(255,255,255,.025)" }}>
                  <input type="hidden" name="telegram_user_id" value={contact.telegram_user_id} />
                  <input type="hidden" name="display_name" value={contact.display_name ?? contact.username ?? ""} />
                  <div className="row">
                    <strong>{contact.display_name || contact.username || "Telegram contact"}</strong>
                    <span className="small">ID: {contact.telegram_user_id}</span>
                  </div>
                  <div className="field">
                    <label>Reply personality</label>
                    <select name="personality" defaultValue={profile?.personality ?? "default"}>
                      <option value="default">Default (based on Telegram contact)</option>
                      <option value="romantic">Romantic</option>
                      <option value="warm">Warm and friendly</option>
                      <option value="playful">Playful</option>
                      <option value="professional">Professional</option>
                    </select>
                  </div>
                  <div className="field">
                    <label>Extra instructions for this contact</label>
                    <textarea name="custom_instructions" defaultValue={profile?.custom_instructions ?? ""} placeholder="Optional contact-specific guidance" />
                  </div>
                  <label style={{ display: "flex", gap: 10, alignItems: "center", margin: "12px 0" }}>
                    <input type="checkbox" name="human_takeover" defaultChecked={!!profile?.human_takeover} /> Human takeover (pause AI for this contact)
                  </label>
                  <label style={{ display: "flex", gap: 10, alignItems: "center", margin: "12px 0" }}>
                    <input type="checkbox" name="notifications_enabled" defaultChecked={profile?.notifications_enabled !== false} /> Contact notifications enabled
                  </label>
                  {summary?.summary && <p className="small"><strong>Conversation memory:</strong> {summary.summary}</p>}
                  <button className="btn secondary">Save contact settings</button>
                </form>
              );
            })}
            {(!conversations || conversations.length === 0) && <p className="small">Contact settings will appear after the worker receives messages.</p>}
          </article>

          <article className="card" style={{ marginTop: 16 }}>
            <h3><Bell size={18} style={{ verticalAlign: "middle", marginRight: 8, color: "var(--green)" }}/>Smart notifications</h3>
            <p className="small">Recent reply and attention events recorded by the worker.</p>
            {(notifications ?? []).map((event) => (
              <div key={event.id} style={{ padding: "10px 0", borderBottom: "1px solid var(--border)" }}>
                <strong>{String(event.event_type).replaceAll("_", " ")}</strong>
                <div className="small">Telegram ID: {event.telegram_user_id} · {new Date(event.created_at).toLocaleString()}</div>
                <div className="small">{event.payload?.emotion ? "Emotion: " + event.payload.emotion + " · " : ""}{event.payload?.message_preview ?? ""}</div>
              </div>
            ))}
            {(!notifications || notifications.length === 0) && <p className="small">No notifications yet.</p>}
          </article>
        </section>
      </div>
    </main>
  );
}
