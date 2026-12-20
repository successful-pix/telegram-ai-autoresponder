"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";

async function adminClient() {
  const supabase = await createClient();
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect("/login");
  if (user.app_metadata?.role !== "admin") {
    throw new Error("Administrator access is required.");
  }
  return supabase;
}

export async function signOut() {
  const supabase = await createClient();
  await supabase.auth.signOut();
  redirect("/login");
}

export async function setBotEnabled(formData: FormData) {
  const supabase = await adminClient();
  const enabled = formData.get("enabled") === "true";

  const { error } = await supabase
    .from("bot_settings")
    .update({ enabled, updated_at: new Date().toISOString() })
    .eq("id", 1);
  if (error) throw new Error(error.message);

  const { error: commandError } = await supabase
    .from("bot_commands")
    .insert({ command: enabled ? "resume" : "pause" });
  if (commandError) throw new Error(commandError.message);

  revalidatePath("/admin");
}

export async function saveSettings(formData: FormData) {
  const supabase = await adminClient();
  const values = {
    system_prompt: String(formData.get("system_prompt") ?? ""),
    language_mode: String(formData.get("language_mode") ?? "auto"),
    voice_enabled: formData.get("voice_enabled") === "on",
    updated_at: new Date().toISOString(),
  };

  const { error } = await supabase.from("bot_settings").update(values).eq("id", 1);
  if (error) throw new Error(error.message);
  revalidatePath("/admin");
}


export async function saveContactSettings(formData: FormData) {
  const supabase = await adminClient();
  const telegram_user_id = String(formData.get("telegram_user_id") ?? "").trim();
  if (!/^\d{1,20}$/.test(telegram_user_id)) throw new Error("Invalid Telegram user ID.");

  const human_takeover = formData.get("human_takeover") === "on";
  const values = {
    telegram_user_id,
    display_name: String(formData.get("display_name") ?? "").slice(0, 120),
    personality: String(formData.get("personality") ?? "default"),
    custom_instructions: String(formData.get("custom_instructions") ?? "").slice(0, 2000),
    human_takeover,
    // The dashboard has no separate AI-enabled checkbox: AI should resume
    // automatically when human takeover is switched off.
    ai_enabled: !human_takeover,
    notifications_enabled: formData.get("notifications_enabled") === "on",
    updated_at: new Date().toISOString(),
  };
  if (!["default", "romantic", "professional", "playful", "warm"].includes(values.personality)) {
    throw new Error("Invalid personality.");
  }

  const { error } = await supabase.from("contact_settings").upsert(values, { onConflict: "telegram_user_id" });
  if (error) redirect("/admin?save_error=" + encodeURIComponent(error.message));
  revalidatePath("/admin");
  redirect("/admin?saved=contact");
}
