import Link from "next/link";
import RealtimeRefresh from "./realtime-refresh";
import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";
import { saveSettings, setBotEnabled, signOut } from "./actions";

export const dynamic = "force-dynamic";

export default async function Admin() {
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

  const [{ data: settings }, { data: status }, { data: conversations, count }] = await Promise.all([
    supabase.from("bot_settings").select("*").eq("id", 1).maybeSingle(),
    supabase.from("bot_status").select("*").eq("id", 1).maybeSingle(),
    supabase.from("conversations").select("id,telegram_user_id,display_name,username,last_message_at", { count: "exact" }).order("last_message_at", { ascending: false }).limit(12),
  ]);

  const online = !!status?.last_seen_at && Date.now() - new Date(status.last_seen_at).getTime() < 120000;
  const enabled = !!settings?.enabled;

  return (
    <main className="wrap">
      <RealtimeRefresh />
      <nav className="nav">
        <Link className="brand" href="/">TELEGRAM<span>·</span>ASSISTANT</Link>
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
          <a className="active" href="#overview">Overview</a>
          <a href="#settings">AI settings</a>
          <a href="#conversations">Conversations</a>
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
                <h3>Automatic reply control</h3>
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
            <h3>AI settings</h3>
            <p className="small">Replies are generated by the OpenAI Responses API. Set the model with the Railway OPENAI_MODEL variable.</p>
            <div className="field">
              <label>Active AI provider</label>
              <input value="OpenAI (cloud API)" readOnly />
            </div>
            <div className="field">
              <label>Model variable</label>
              <input value="OPENAI_MODEL (default: gpt-6-luna)" readOnly />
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
            <h3>Recent conversations</h3>
            <p className="small">Latest Telegram contacts saved by the worker.</p>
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
        </section>
      </div>
    </main>
  );
}
