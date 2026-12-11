/**
 * The clipping rule: about one clip for every full minute of recording, each
 * about 30 seconds (20 to 45), up to 12. A 2-minute video makes two 30-second
 * clips, a 5-minute one five, a 20-minute webinar twelve. Recordings shorter
 * than 2 minutes are posted whole rather than clipped.
 */
export const CLIP_RULE = { target: 30, min: 20, max: 45, perMinute: 1, most: 12, shortestRecording: 120 } as const;

/** How many clips a recording of this length makes under the rule. */
export const clipCount = (durationSec: number) => Math.max(1, Math.min(CLIP_RULE.most, Math.floor((durationSec / 60) * CLIP_RULE.perMinute)));
