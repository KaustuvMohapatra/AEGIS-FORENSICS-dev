// src/utils/api.js
// Single source of truth for the backend location.
// Override per environment with VITE_API_BASE_URL (see .env.example).
export const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:10000").replace(/\/+$/, "");
const BACKEND_URL = API_BASE;

// Resolve an evidence image URL from whatever the backend sends:
// a full URL, "/uploads/..." or a bare "uploads/..." path.
export function resolveImageUrl(record) {
  const raw = record?.file_path || record?.image_url || record?.url || null;
  if (!raw) return null;
  if (raw.startsWith("http://") || raw.startsWith("https://")) return raw;
  return `${API_BASE}/${raw.replace(/^\/+/, "")}`;
}

// Optional chain-of-custody fields, sent only when present.
//   clientHash – SHA-256 computed on the capture device; the server rejects the
//                upload if the bytes it received hash differently.
//   badge, gps – { lat, lng } numbers from the browser's geolocation.
function appendCustody(fd, { clientHash, badge, gps } = {}) {
  if (clientHash) fd.append("client_hash", clientHash);
  if (badge) fd.append("badge", badge);
  if (gps && Number.isFinite(gps.lat) && Number.isFinite(gps.lng)) {
    fd.append("gps_lat", String(gps.lat));
    fd.append("gps_lng", String(gps.lng));
  }
}

// ── Core forensic analysis ────────────────────────────────────────
export const analyzeEvidenceAtBackend = async (file, moduleType, officerName = "Unknown Officer", caseNum = "CAS-UNKNOWN", custody = {}) => {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("officer_name", officerName);
  fd.append("case_num", caseNum);
  appendCustody(fd, custody);
  try {
    if (moduleType === "facial_recognition" || moduleType === "face") {
      const res = await fetch(`${BACKEND_URL}/analyze-face`, { method: "POST", body: fd });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Facial recognition failed.");
      return await res.json();
    }
    fd.append("module_type", moduleType);
    const res = await fetch(`${BACKEND_URL}/analyze`, { method: "POST", body: fd });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Analysis failed.");
    return await res.json();
  } catch (e) { console.error("analyzeEvidenceAtBackend:", e); throw e; }
};

// ── 1-to-1 suspect verification ───────────────────────────────────
export const verifySuspect = async (file, suspectName, officerName = "Unknown Officer", caseNum = "CAS-UNKNOWN", custody = {}) => {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("suspect_name", suspectName);
  fd.append("officer_name", officerName);
  fd.append("case_num", caseNum);
  appendCustody(fd, custody);
  try {
    const res = await fetch(`${BACKEND_URL}/verify-suspect`, { method: "POST", body: fd });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Verification failed.");
    return await res.json();
  } catch (e) { console.error("verifySuspect:", e); throw e; }
};

// ── List suspects ─────────────────────────────────────────────────
export const listSuspects = async () => {
  const res = await fetch(`${BACKEND_URL}/list-suspects`);
  if (!res.ok) throw new Error("Could not load suspect list.");
  return await res.json();
};

// ── Verification history ──────────────────────────────────────────
export const getVerifications = async (caseNum = null) => {
  const url = caseNum
    ? `${BACKEND_URL}/get-verifications?case_num=${encodeURIComponent(caseNum)}`
    : `${BACKEND_URL}/get-verifications`;
  const res = await fetch(url);
  if (!res.ok) throw new Error("Could not fetch verifications.");
  return await res.json();
};

// ── Single evidence integrity check ──────────────────────────────
// Re-hashes one evidence file on disk and compares to the sealed hash.
// Returns: { result: "INTACT"|"TAMPERED"|"MISSING", flagged, original_hash, recomputed_hash, ... }
export const verifyEvidenceIntegrity = async (evidenceId, officerName = "Unknown Officer", caseNum = "CAS-UNKNOWN") => {
  const fd = new FormData();
  fd.append("evidence_id",  evidenceId);
  fd.append("officer_name", officerName);
  fd.append("case_num",     caseNum);
  try {
    const res = await fetch(`${BACKEND_URL}/verify-evidence-integrity`, { method: "POST", body: fd });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Integrity check failed.");
    return await res.json();
  } catch (e) { console.error("verifyEvidenceIntegrity:", e); throw e; }
};

// ── Batch case integrity check ────────────────────────────────────
// Re-hashes every file in a case. Returns a full report.
// Returns: { all_clear, total, intact, tampered, missing, records: [...] }
export const verifyCaseIntegrity = async (caseNum, officerName = "Unknown Officer") => {
  const fd = new FormData();
  fd.append("case_num",     caseNum);
  fd.append("officer_name", officerName);
  try {
    const res = await fetch(`${BACKEND_URL}/verify-case-integrity`, { method: "POST", body: fd });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Case integrity check failed.");
    return await res.json();
  } catch (e) { console.error("verifyCaseIntegrity:", e); throw e; }
};

// ── Whole-ledger hash chain check ─────────────────────────────────
// Returns: { valid, total, head_hash, first_broken_id, issues: [{ evidence_id, problem, detail }] }
export const verifyLedgerChain = async () => {
  const res = await fetch(`${BACKEND_URL}/verify-chain`);
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Chain verification failed.");
  return await res.json();
};

// ── Health ────────────────────────────────────────────────────────
// Returns: { status: "ok" | "degraded", models: { damage: bool, ... } }
export const getHealth = async (signal) => {
  const res = await fetch(`${BACKEND_URL}/health`, { signal });
  if (!res.ok) throw new Error("Health check failed.");
  return await res.json();
};

// ── Full ledger ───────────────────────────────────────────────────
export const getLedger = async () => {
  const res = await fetch(`${BACKEND_URL}/get-ledger`);
  if (!res.ok) throw new Error("Could not fetch ledger.");
  return await res.json();
};
