// Encrypts the Gemini API key with an access code, for web/site-config.json.
//
// The public site then shows an "Accès réservé" screen: whoever types the code
// unlocks the key in their browser; without it, the encrypted key is useless.
//
// Usage (the key and the code never go into the repository in clear):
//   GEMINI_API_KEY=... node scripts/lock_key.mjs            -> generates a new access code
//   GEMINI_API_KEY=... ACCESS_CODE=... node scripts/lock_key.mjs
// It updates web/site-config.json and prints the access code to give to the team.
//
// Admin code (base management and settings): a separate code, of which only a
// PBKDF2 hash is published. Generated each run unless ADMIN_CODE is given;
// ADMIN_ONLY=1 changes the admin code without touching the encrypted key.
import { webcrypto as crypto } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";

const ITERATIONS = 600_000;
const ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"; // no 0/O, 1/I/L

// Same normalisation as the page: case and spaces do not matter.
export const normalizeCode = (code) => code.trim().toUpperCase().replace(/\s+/g, "");

function newCode() {
  const bytes = crypto.getRandomValues(new Uint8Array(12));
  const chars = [...bytes].map((b) => ALPHABET[b % ALPHABET.length]).join("");
  return `IJC-${chars.slice(0, 4)}-${chars.slice(4, 8)}-${chars.slice(8)}`;
}

const b64 = (u8) => Buffer.from(u8).toString("base64");

export async function lock(key, code) {
  const enc = new TextEncoder();
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const base = await crypto.subtle.importKey("raw", enc.encode(normalizeCode(code)), "PBKDF2", false, ["deriveKey"]);
  const aes = await crypto.subtle.deriveKey(
    { name: "PBKDF2", salt, iterations: ITERATIONS, hash: "SHA-256" },
    base, { name: "AES-GCM", length: 256 }, false, ["encrypt"]);
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, aes, enc.encode(key)));
  return { kdf: "PBKDF2-SHA256", iter: ITERATIONS, salt: b64(salt), iv: b64(iv), ct: b64(ct) };
}

export async function adminHash(code) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(normalizeCode(code)), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", salt, iterations: ITERATIONS, hash: "SHA-256" }, base, 256);
  return { kdf: "PBKDF2-SHA256", iter: ITERATIONS, salt: b64(salt), hash: b64(new Uint8Array(bits)) };
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const key = (process.env.GEMINI_API_KEY || "").trim();
  const adminOnly = process.env.ADMIN_ONLY === "1";
  if (!key && !adminOnly) {
    console.error("Indiquez la clé : GEMINI_API_KEY=... node scripts/lock_key.mjs");
    process.exit(1);
  }
  const path = new URL("../web/site-config.json", import.meta.url);
  const config = JSON.parse(readFileSync(path, "utf8"));
  const admin = process.env.ADMIN_CODE || newCode();
  config.admin = await adminHash(admin);
  if (!adminOnly) {
    const code = process.env.ACCESS_CODE || newCode();
    if (normalizeCode(code) === normalizeCode(admin)) throw new Error("Le code admin doit être différent du code d'accès.");
    config.locked = await lock(key, code);
    console.log("Code d'accès à donner à l'équipe : " + code);
  }
  writeFileSync(path, JSON.stringify(config, null, 2) + "\n");
  console.log("Code admin (responsables uniquement) : " + admin);
  console.log("web/site-config.json mis à jour.");
}
