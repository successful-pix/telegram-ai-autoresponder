"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase/client";

export default function RealtimeRefresh() {
  const router = useRouter();
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    const supabase = createClient();
    const channel = supabase
      .channel("telegram-admin-live")
      .on("postgres_changes", { event: "*", schema: "public", table: "bot_settings" }, () => router.refresh())
      .on("postgres_changes", { event: "*", schema: "public", table: "bot_status" }, () => router.refresh())
      .on("postgres_changes", { event: "*", schema: "public", table: "bot_commands" }, () => router.refresh())
      .on("postgres_changes", { event: "*", schema: "public", table: "conversations" }, () => router.refresh())
      .on("postgres_changes", { event: "*", schema: "public", table: "messages" }, () => router.refresh())
      .subscribe((status) => setConnected(status === "SUBSCRIBED"));

    return () => { void supabase.removeChannel(channel); };
  }, [router]);

  return <div aria-live="polite" style={{fontSize:12,color:connected?"#63e6be":"#ffb1a8",paddingTop:6}}>
    {connected ? "● Live database updates connected" : "○ Connecting to live database…"}
  </div>;
}