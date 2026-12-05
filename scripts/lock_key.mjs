// Access codes of the public site, written to web/site-config.json (and web/pm-data.json).
//
// Three codes, none stored in clear anywhere:
//   access  all members: unlocks the tool (the Gemini key is encrypted with it)
//   pm      project managers: unlocks the tool AND the "Espace PM" (confidential figures),
//           whose content is encrypted in web/pm-data.json
//   admin   managers: base of reference deliverables and settings (only a PBKDF2 hash is published)
//
// Usage (the key and the codes never go into the repository in clear):
//   GEMINI_API_KEY=... node scripts/lock_key.mjs                 -> new codes for all three
//   GEMINI_API_KEY=... CODES=pm node scripts/lock_key.mjs        -> only a new PM code
//   CODES=admin node scripts/lock_key.mjs                        -> only a new admin code (no key needed)
// Choose a code yourself with ACCESS_CODE=..., PM_CODE=..., ADMIN_CODE=...
// Changing the PM code keeps the Espace PM content only if the old code is given: OLD_PM_CODE=...
// (otherwise the Espace PM starts empty again).
import { webcrypto as crypto } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";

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
const unb64 = (s) => new Uint8Array(Buffer.from(s, "base64"));
const rnd = (n) => crypto.getRandomValues(new Uint8Array(n));

async function codeKey(code, salt, usage) {
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(normalizeCode(code)), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({ name: "PBKDF2", salt, iterations: ITERATIONS, hash: "SHA-256" },
    base, { name: "AES-GCM", length: 256 }, false, usage);
}

/** Encrypts a text with a code: {kdf, iter, salt, iv, ct}. */
export async function lock(text, code) {
  const salt = rnd(16), iv = rnd(12);
  const aes = await codeKey(code, salt, ["encrypt"]);
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, aes, new TextEncoder().encode(text)));
  return { kdf: "PBKDF2-SHA256", iter: ITERATIONS, salt: b64(salt), iv: b64(iv), ct: b64(ct) };
}

export async function unlock(box, code) {
  const aes = await codeKey(code, unb64(box.salt), ["decrypt"]);
  return new TextDecoder().decode(await crypto.subtle.decrypt({ name: "AES-GCM", iv: unb64(box.iv) }, aes, unb64(box.ct)));
}

export async function adminHash(code) {
  const salt = rnd(16);
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(normalizeCode(code)), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", salt, iterations: ITERATIONS, hash: "SHA-256" }, base, 256);
  return { kdf: "PBKDF2-SHA256", iter: ITERATIONS, salt: b64(salt), hash: b64(new Uint8Array(bits)) };
}

/** Encrypts the Espace PM content with the content key (base64 of 32 bytes). */
export async function sealPm(data, contentKey) {
  const key = await crypto.subtle.importKey("raw", unb64(contentKey), "AES-GCM", false, ["encrypt"]);
  const iv = rnd(12);
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, new TextEncoder().encode(JSON.stringify(data))));
  return { format: "ijc-pm", version: 1, iv: b64(iv), ct: b64(ct) };
}

// Empty template: the PMs fill in the figures themselves.
export const PM_TEMPLATE = {
  updated: null,
  figures: [
    { label: "Chiffre d'affaires de l'année en cours", value: "", note: "" },
    { label: "Chiffre d'affaires de l'année précédente", value: "", note: "" },
    { label: "Prix moyen d'une mission (facturé au client)", value: "", note: "" },
    { label: "Rémunération d'un consultant par case", value: "", note: "" },
    { label: "Rémunération d'un PM par mission", value: "", note: "" },
    { label: "Part conservée par IJC", value: "", note: "" },
  ],
  notes: "",
};

if (import.meta.url === `file://${process.argv[1]}`) {
  const todo = new Set((process.env.CODES || (process.env.ADMIN_ONLY === "1" ? "admin" : "access,admin,pm"))
    .split(",").map((s) => s.trim()).filter(Boolean));
  const key = (process.env.GEMINI_API_KEY || "").trim();
  if ((todo.has("access") || todo.has("pm")) && !key) {
    console.error("Indiquez la clé : GEMINI_API_KEY=... node scripts/lock_key.mjs");
    process.exit(1);
  }
  const path = new URL("../web/site-config.json", import.meta.url);
  const pmPath = new URL("../web/pm-data.json", import.meta.url);
  const config = JSON.parse(readFileSync(path, "utf8"));
  const codes = {};

  if (todo.has("access")) {
    codes.access = process.env.ACCESS_CODE || newCode();
    config.locked = await lock(key, codes.access);
  }
  if (todo.has("admin")) {
    codes.admin = process.env.ADMIN_CODE || newCode();
    config.admin = await adminHash(codes.admin);
  }
  if (todo.has("pm")) {
    codes.pm = process.env.PM_CODE || newCode();
    let contentKey = null;
    if (config.pm && process.env.OLD_PM_CODE) contentKey = await unlock(config.pm, process.env.OLD_PM_CODE);
    config.locked_pm = await lock(key, codes.pm);   // the PM code also unlocks the tool
    if (contentKey) {
      config.pm = await lock(contentKey, codes.pm);
      console.log("Espace PM : contenu conservé.");
    } else {
      if (existsSync(pmPath)) console.log("Espace PM : nouveau contenu vide (donnez OLD_PM_CODE pour garder l'ancien).");
      contentKey = b64(rnd(32));
      config.pm = await lock(contentKey, codes.pm);
      writeFileSync(pmPath, JSON.stringify(await sealPm(PM_TEMPLATE, contentKey)) + "\n");
    }
  }
  const all = Object.values(codes).map(normalizeCode);
  if (new Set(all).size !== all.length) throw new Error("Les codes doivent être différents.");
  writeFileSync(path, JSON.stringify(config, null, 2) + "\n");
  if (codes.access) console.log("Code membres : " + codes.access);
  if (codes.pm) console.log("Code PM : " + codes.pm);
  if (codes.admin) console.log("Code admin : " + codes.admin);
  console.log("web/site-config.json mis à jour.");
}
