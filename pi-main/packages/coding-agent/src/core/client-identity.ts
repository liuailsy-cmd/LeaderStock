import { type ClientIdentity, PI_ATTRIBUTION } from "@earendil-works/pi-ai";
import type { GoogleAiUltraClient } from "@earendil-works/pi-ai/providers/google-ai-ultra";
import { VERSION } from "../config.ts";

/** Forks must supply their own Google Desktop OAuth client for the optional AI Ultra login. */
export const PI_GOOGLE_AI_ULTRA_CLIENT: GoogleAiUltraClient = {
	clientId: process.env.PI_GOOGLE_AI_ULTRA_CLIENT_ID ?? "",
	clientSecret: process.env.PI_GOOGLE_AI_ULTRA_CLIENT_SECRET ?? "",
};

/**
 * How pi's requests identify it to providers: a detailed `User-Agent` with pi's version, and attribution to pi as a
 * CLI agent.
 */
export function getClientIdentity(): ClientIdentity {
	return {
		userAgent: "detailed",
		version: VERSION,
		client: "pi-coding-agent",
		attribution: PI_ATTRIBUTION,
	};
}
