/**
 * "Serveur IJC" for the AI Quality Assistant — a Cloudflare Worker (free plan).
 *
 * It keeps the Gemini API key secret and lets IJC members use the online tool
 * with a shared team code, without a personal key.
 *
 * Settings (Cloudflare dashboard > Worker > Settings > Variables and Secrets):
 *   GEMINI_API_KEY        secret  key from https://aistudio.google.com/apikey
 *   TEAM_CODE             secret  code given to IJC members
 *   GEMINI_MODEL          text    optional, default "gemini-3.6-flash" (fast on the free tier);
 *                                 "gemini-flash-lite-latest" is used when it is overloaded or out of quota
 *   GEMINI_MODEL_COMPLEX  text    optional, model for the in-depth review
 *   ALLOWED_ORIGINS       text    optional, e.g. "https://mmalaisse.github.io"
 *                                 (comma-separated; default "*")
 *
 * The page sends {prompt, tier} with the header "x-team-code" and receives
 * {text, truncated, model}. Nothing is stored.
 */
const MAX_PROMPT_CHARS = 400_000;

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    const allowed = (env.ALLOWED_ORIGINS || "*").split(",").map((s) => s.trim()).filter(Boolean);
    const allowOrigin = allowed.includes("*") ? "*" : allowed.includes(origin) ? origin : allowed[0];
    const cors = {
      "Access-Control-Allow-Origin": allowOrigin,
      "Access-Control-Allow-Methods": "POST, OPTIONS",
      "Access-Control-Allow-Headers": "content-type, x-team-code",
      "Access-Control-Max-Age": "86400",
      Vary: "Origin",
    };
    const json = (obj, status = 200) =>
      new Response(JSON.stringify(obj), {
        status,
        headers: { ...cors, "content-type": "application/json; charset=utf-8" },
      });

    // Calls from another website are refused (browsers send Origin; tools that omit it still need the team code).
    if (!allowed.includes("*") && origin && !allowed.includes(origin)) {
      return new Response("Origine non autorisée.", { status: 403 });
    }
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    if (request.method !== "POST") return json({ error: "Utilisez POST." }, 405);
    if (!env.TEAM_CODE || !env.GEMINI_API_KEY) {
      return json({ error: "Serveur mal configuré : TEAM_CODE et GEMINI_API_KEY sont requis." }, 500);
    }
    if (!safeEqual(request.headers.get("x-team-code") || "", env.TEAM_CODE)) {
      return json({ error: "Code équipe incorrect." }, 401);
    }

    let body;
    try {
      body = await request.json();
    } catch {
      return json({ error: "Requête illisible." }, 400);
    }
    const prompt = String(body?.prompt || "");
    if (!prompt) return json({ error: "Requête vide." }, 400);
    if (prompt.length > MAX_PROMPT_CHARS) return json({ error: "Document trop long." }, 413);

    const models = [
      ...new Set([
        (body.tier === "complex" && env.GEMINI_MODEL_COMPLEX) || env.GEMINI_MODEL || "gemini-3.6-flash",
        "gemini-flash-lite-latest",
      ]),
    ];
    let r, data, model;
    for (model of models) {
      r = await fetch(
        `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`,
        {
          method: "POST",
          headers: { "content-type": "application/json", "x-goog-api-key": env.GEMINI_API_KEY },
          body: JSON.stringify({
            contents: [{ role: "user", parts: [{ text: prompt }] }],
            generationConfig: { temperature: 0.2, responseMimeType: "application/json", maxOutputTokens: 32768 },
          }),
        },
      );
      data = await r.json().catch(() => ({}));
      // overloaded, out of free quota or retired: try the next model
      if (![404, 429, 500, 503].includes(r.status)) break;
    }
    if (!r.ok) {
      return json({ error: "Gemini : " + (data?.error?.message || r.statusText) }, r.status === 429 ? 429 : 502);
    }
    const c = data.candidates?.[0];
    if (!c) {
      return json({ error: `Gemini n'a pas répondu (${data.promptFeedback?.blockReason || "réponse vide"}).` }, 502);
    }
    const text = (c.content?.parts || []).filter((p) => !p.thought).map((p) => p.text || "").join("");
    return json({ text, truncated: c.finishReason === "MAX_TOKENS", model });
  },
};

/** Constant-time comparison of the team code. */
function safeEqual(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}
