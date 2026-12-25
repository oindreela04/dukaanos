import React, { useState } from "react";
import { CheckCircle2, LogOut, ShieldAlert } from "lucide-react";
import { api } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Badge, Button, Card, PageHeader, inputCls, labelCls } from "../components/UI";
import type { Lang } from "../types";

export default function SettingsPage() {
  const { shop, system, refreshShop, logout } = useAuth();
  const [name, setName] = useState(shop?.name || "");
  const [ownerName, setOwnerName] = useState(shop?.owner_name || "");
  const [phone, setPhone] = useState(shop?.phone || "");
  const [address, setAddress] = useState(shop?.address || "");
  const [lang, setLang] = useState<Lang>(shop?.preferred_language || "bn-IN");
  const [confirmMode, setConfirmMode] = useState<"smart" | "always">(shop?.voice_confirm_mode || "smart");
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg(null);
    try {
      const updated = await api.updateShop({
        name,
        owner_name: ownerName,
        phone: phone || null,
        address: address || null,
        preferred_language: lang,
        voice_confirm_mode: confirmMode,
      });
      refreshShop(updated);
      setSavedMsg("Shop settings saved.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6 max-w-2xl">
      <PageHeader
        title="Shop Settings"
        subtitle="Configure your shop profile, default voice language, and AI confirmation safety."
      />

      <Card className="p-6">
        <form onSubmit={save} className="space-y-4">
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className={labelCls}>Shop Name</label>
              <input className={inputCls} required value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div>
              <label className={labelCls}>Owner Name</label>
              <input className={inputCls} required value={ownerName} onChange={(e) => setOwnerName(e.target.value)} />
            </div>
          </div>
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className={labelCls}>Phone (printed on receipts)</label>
              <input className={inputCls} value={phone} onChange={(e) => setPhone(e.target.value)} />
            </div>
            <div>
              <label className={labelCls}>Default Voice Language</label>
              <select className={inputCls} value={lang} onChange={(e) => setLang(e.target.value as Lang)}>
                <option value="bn-IN">বাংলা (Bengali)</option>
                <option value="hi-IN">हिन्दी (Hindi)</option>
                <option value="en-IN">English (India)</option>
              </select>
            </div>
          </div>
          <div>
            <label className={labelCls}>Shop Address (printed on receipts)</label>
            <input className={inputCls} value={address} onChange={(e) => setAddress(e.target.value)} />
          </div>
          <div>
            <label className={labelCls}>Voice Transaction Confirmation Mode</label>
            <select
              className={inputCls}
              value={confirmMode}
              onChange={(e) => setConfirmMode(e.target.value as "smart" | "always")}
            >
              <option value="smart">Smart (confirm only ambiguous, large &gt;₹10,000, or duplicate entries)</option>
              <option value="always">Always ask for confirmation before saving any voice transaction</option>
            </select>
          </div>

          {savedMsg && <p className="text-xs font-medium text-emerald-700">{savedMsg}</p>}
          <Button type="submit" loading={saving}>
            Save Settings
          </Button>
        </form>
      </Card>

      {/* AI Service Status */}
      <Card className="p-6 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Sarvam AI Integration Status</h3>
          {system?.sarvam_configured ? (
            <Badge tone="emerald">
              <CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Configured
            </Badge>
          ) : (
            <Badge tone="amber">
              <ShieldAlert className="w-3.5 h-3.5 mr-1" /> API Key Missing
            </Badge>
          )}
        </div>
        {system && (
          <div className="text-xs text-slate-600 space-y-1">
            <p>Speech-to-Text: <code>{system.stt_model}</code></p>
            <p>System-1 Decision Triage: <code>{system.prism_model || "sarvam-prism"}</code></p>
            <p>Reasoning / Tool Calling: <code>{system.llm_model}</code></p>
            <p>Text-to-Speech: <code>{system.tts_model}</code></p>
            <p>Messaging Provider: <code>Manual WhatsApp / SMS links (approval required)</code></p>
          </div>
        )}
      </Card>

      <Card className="p-6 flex items-center justify-between">
        <div>
          <p className="text-sm font-semibold text-slate-900">Sign Out</p>
          <p className="text-xs text-slate-500">End your current session on this device.</p>
        </div>
        <Button variant="danger" size="sm" onClick={logout}>
          <LogOut className="w-4 h-4" /> Log Out
        </Button>
      </Card>
    </div>
  );
}
