import type { VercelRequest, VercelResponse } from "@vercel/node";
import { query } from "./_lib/db.js";
import { validateDiscordWebhook } from "./_lib/security.js";

type Channel = "discord" | "email" | "both";

function requestBody(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object"
    ? value as Record<string, unknown>
    : {};
}

export default async function handler(req: VercelRequest, res: VercelResponse) {
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).json({ error: "Method not allowed" });
  }

  const body = requestBody(req.body);
  const userId = typeof body.user_id === "string" ? body.user_id.trim() : "";
  const channelValue = body.channel ?? "discord";
  if (!["discord", "email", "both"].includes(String(channelValue))) {
    return res.status(400).json({ error: "channel must be discord, email, or both" });
  }
  const channel = channelValue as Channel;

  try {
    const users = userId
      ? await query(
          "SELECT email, discord_webhook_url FROM users WHERE id = $1 LIMIT 1",
          [userId],
        )
      : [];
    if (userId && !users[0]) return res.status(404).json({ error: "Profile not found" });

    const email = users[0]?.email;
    const webhook = users[0]?.discord_webhook_url || process.env.ADMIN_DISCORD_WEBHOOK_URL;
    const sent: string[] = [];

    if (channel === "discord" || channel === "both") {
      if (!webhook || !(await validateDiscordWebhook(String(webhook)))) {
        return res.status(400).json({ error: "A valid Discord webhook is not configured" });
      }
      const response = await fetch(String(webhook), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        redirect: "error",
        body: JSON.stringify({
          embeds: [{
            title: "JobPulse test notification",
            description: "Your Discord alert connection is working.",
            color: 0x2563eb,
          }],
        }),
      });
      if (!response.ok) return res.status(502).json({ error: "Discord rejected the test notification" });
      sent.push("discord");
    }

    if (channel === "email" || channel === "both") {
      const apiKey = process.env.RESEND_API_KEY;
      if (!apiKey || typeof email !== "string" || !email) {
        return res.status(400).json({ error: "Email delivery is not configured for this profile" });
      }
      const response = await fetch("https://api.resend.com/emails", {
        method: "POST",
        headers: {
          Authorization: `Bearer ${apiKey}`,
          "Content-Type": "application/json",
        },
        redirect: "error",
        body: JSON.stringify({
          from: "JobPulse <alerts@resend.dev>",
          to: [email],
          subject: "JobPulse test notification",
          html: "<p>Your JobPulse email connection is working.</p>",
        }),
      });
      if (!response.ok) return res.status(502).json({ error: "Email provider rejected the test notification" });
      sent.push("email");
    }

    return res.status(200).json({ ok: true, channels: sent });
  } catch {
    return res.status(500).json({ error: "Unable to send test notification" });
  }
}
