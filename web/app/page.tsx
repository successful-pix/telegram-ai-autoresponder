import Link from "next/link";
import { ArrowRight, Bot, MessagesSquare, SlidersHorizontal, ShieldCheck, Activity, Sparkles } from "lucide-react";

export default function Home() {
  return (
    <main className="wrap landing">
      <nav className="nav">
        <Link href="/" className="brand brand-lockup"><span className="brand-mark"><Bot size={21}/></span> TELEGRAM<span>·</span>ASSISTANT</Link>
        <div className="row"><span className="pill"><span className="status-dot"/> PRIVATE CONTROL CENTER</span><Link className="btn secondary" href="/login">Sign in <ArrowRight size={15}/></Link></div>
      </nav>
      <section className="hero landing-hero">
        <div className="eyebrow"><Sparkles size={15}/> YOUR BOT. YOUR RULES.</div>
        <h1>Your conversations.<br/><span>Under control.</span></h1>
        <p>One secure place to manage your Telegram AI assistant. Monitor activity, review conversations, fine-tune replies and take control whenever you need.</p>
        <div className="row hero-actions"><Link className="btn" href="/login">Open dashboard <ArrowRight size={17}/></Link><a className="btn secondary" href="#features">Explore features</a></div>
        <div className="dashboard-preview" aria-label="Dashboard preview illustration">
          <div className="preview-top"><div className="preview-brand"><span className="preview-logo"><Bot size={16}/></span> Assistant control <span className="preview-live"><i/> SYSTEM ONLINE</span></div><div className="preview-dots"><i/><i/><i/></div></div>
          <div className="preview-body">
            <aside className="preview-sidebar"><div className="preview-side-active"><Activity size={14}/> Overview</div><div><SlidersHorizontal size={14}/> AI settings</div><div><MessagesSquare size={14}/> Conversations</div></aside>
            <div className="preview-main"><div className="preview-heading">Good to see you <span>✦</span><small>Your assistant at a glance</small></div><div className="preview-stats"><div><small>Worker status</small><b className="preview-green">● Connected</b></div><div><small>Conversations</small><b>128</b></div><div><small>Auto replies</small><b>ON</b></div></div><div className="preview-activity"><div className="preview-activity-title">Recent activity <span>LIVE</span></div><div className="preview-message"><span className="preview-avatar">M</span><div><b>New conversation</b><small>Message received · Just now</small></div><em>Active</em></div><div className="preview-message"><span className="preview-avatar alt">A</span><div><b>AI reply sent</b><small>Automatic response · 2 min ago</small></div><em>Done</em></div></div></div>
          </div>
        </div>
      </section>
      <section id="features" className="feature-section"><div className="eyebrow">BUILT FOR CLARITY</div><h2>Everything in one control room.</h2><div className="grid">
        <article className="card feature-card"><div className="feature-icon"><Activity size={21}/></div><div className="eyebrow">01 / CONTROL</div><h3>Pause and resume</h3><p className="muted">Check worker status and switch automatic replies on or off whenever you choose.</p></article>
        <article className="card feature-card"><div className="feature-icon"><MessagesSquare size={21}/></div><div className="eyebrow">02 / CONVERSATIONS</div><h3>Stay in the loop</h3><p className="muted">Keep track of saved contacts, recent messages and conversation activity.</p></article>
        <article className="card feature-card"><div className="feature-icon"><SlidersHorizontal size={21}/></div><div className="eyebrow">03 / AI SETTINGS</div><h3>Shape the replies</h3><p className="muted">Adjust instructions, language behaviour, voice replies and contact preferences.</p></article>
      </div></section>
      <footer className="landing-footer"><span className="brand"><Bot size={17}/> TELEGRAM<span>·</span>ASSISTANT</span><span><ShieldCheck size={14}/> Private admin access · Powered by Supabase</span></footer>
    </main>
  );
}