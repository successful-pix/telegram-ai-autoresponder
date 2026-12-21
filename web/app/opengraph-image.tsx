import { ImageResponse } from "next/og";

export const runtime = "edge";
export const alt = "Telegram Assistant — Your conversations, under control.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpenGraphImage() {
  return new ImageResponse(
    <div style={{width:"100%",height:"100%",display:"flex",flexDirection:"column",justifyContent:"space-between",padding:"66px 76px",background:"linear-gradient(135deg,#080d19 0%,#101d30 58%,#123b38 100%)",color:"#f5f7fb",fontFamily:"Arial"}}>
      <div style={{display:"flex",alignItems:"center",gap:16,fontSize:25,fontWeight:700,letterSpacing:2}}>
        <div style={{width:54,height:54,borderRadius:16,background:"#63e6be",color:"#07120f",display:"flex",alignItems:"center",justifyContent:"center",fontSize:30}}>✦</div>
        TELEGRAM <span style={{color:"#63e6be"}}>·</span> ASSISTANT
        <div style={{marginLeft:"auto",fontSize:15,fontWeight:600,letterSpacing:1,color:"#9debd5",border:"1px solid #38675e",borderRadius:30,padding:"12px 18px"}}>PRIVATE CONTROL CENTER</div>
      </div>
      <div style={{display:"flex",flexDirection:"column",gap:18}}>
        <div style={{fontSize:20,color:"#63e6be",letterSpacing:4,fontWeight:700}}>YOUR BOT. YOUR RULES.</div>
        <div style={{fontSize:72,lineHeight:1.04,fontWeight:700,letterSpacing:-3}}>Your conversations.<br/><span style={{color:"#63e6be"}}>Under control.</span></div>
        <div style={{fontSize:25,color:"#b6c3d4",maxWidth:850,lineHeight:1.4}}>Manage your Telegram AI assistant from one secure dashboard.</div>
      </div>
      <div style={{display:"flex",gap:18}}>
        {["WORKER STATUS  ·  CONNECTED","CONVERSATIONS  ·  MANAGED","AI SETTINGS  ·  YOUR RULES"].map((item)=><div key={item} style={{border:"1px solid #34465c",background:"#152337",borderRadius:14,padding:"16px 20px",fontSize:15,color:"#d8e4ef"}}>{item}</div>)}
      </div>
    </div>,
    { ...size }
  );
}