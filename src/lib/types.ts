import type { StoredStoryboard } from "./video/storyboard";

export type StageId = "idea" | "script" | "record" | "edit" | "review" | "post";

export type VideoFormat = "short" | "long";

export type PlatformId = "youtube" | "youtube_shorts" | "instagram" | "tiktok" | "facebook" | "linkedin" | "x";

export type Category =
  | "Tax Planning"
  | "Retirement"
  | "Equity Comp"
  | "Estate Planning"
  | "Market Commentary"
  | "Charitable Giving"
  | "Wealth Strategy";

export type ComplianceStatus = "draft" | "submitted" | "changes_requested" | "approved";

/** "draft": finished and saved, not posted anywhere yet. */
export type VideoStatus = "in_progress" | "draft" | "scheduled" | "published";

export type ThumbStyle = "navy" | "ivory" | "brass" | "slate";
export type Pose = "center" | "left" | "right" | "point" | "think" | "crossed";

export interface ThumbnailSpec {
  style: ThumbStyle;
  pose: Pose;
  headline: string;
  /** word(s) in the headline drawn in the accent color */
  accent?: string;
}

export interface Script {
  hook: string;
  body: string[];
  cta: string;
}

export interface PlatformMetrics {
  platform: PlatformId;
  views: number;
  watchTimeSec: number; // avg view duration
  engagementRate: number; // %
  followers: number; // net new
  linkClicks: number;
  inquiries: number;
}

export interface Video {
  id: string;
  title: string;
  category: Category;
  format: VideoFormat;
  stage: StageId;
  status: VideoStatus;
  mode: "evergreen" | "timely";
  lastEdited: string; // ISO
  createdAt: string;
  outline: string[];
  /** The subject and angle of the idea it was made from (see ai/angles). */
  subject?: string;
  angle?: string;
  thumbnail?: ThumbnailSpec;
  script?: Script;
  /** "upload": a finished video the advisor brought in, skipping Idea and Script; its words come from the transcript. */
  source?: "upload" | "clip";
  /** A clip cut from a longer video: which one, and the part of it (seconds into the recording). */
  clipOf?: { videoId: string; start: number; end: number };
  runtimeSec: number;
  platforms: PlatformId[];
  scheduledFor?: string;
  publishedAt?: string;
  compliance: ComplianceStatus;
  metrics?: PlatformMetrics[];
  /** Final rendered video from the AI edit (see src/lib/video). */
  outputUrl?: string;
  /** The rendered MP4 in platform storage. */
  output?: RenderedVideo;
  /** Exactly what went out, kept for books-and-records. */
  posts?: PostRecord[];
  /** The recorded take, saved to platform storage. */
  take?: StoredTake;
  /** The automatic finish (pauses cut, captions, effects): its job and how far it is. Its result becomes `output`. */
  reel?: { jobId: string; status: "working" | "ready" | "failed"; stage?: string; error?: string; options: ReelOptions; motion19Count?: number; startedAt: string };
  /** Last finished AI Edit analysis, so the transcript survives a reload. */
  analysisJobId?: string;
  /** The edit's storyboard (scene by scene, planned before rendering) and its approval. The render needs it approved. */
  storyboard?: StoredStoryboard;
  /** Rendered cover images, one per shape. */
  covers?: Partial<Record<VideoFormat, CoverImage>>;
  /** The latest request for the team to post this video (mirrors the server). */
  /** Put the advisor's calendar link in this video's captions and end card. On unless set to false. */
  bookingLink?: boolean;
  /** Start the video on its cover, so it's the first thing people (and the networks) see. On unless set to false. */
  coverIntro?: boolean;
  teamPost?: { id: string; status: "submitted" | "in_buffer" | "scheduled" | "posted" | "returned" | "cancelled"; at?: string; note?: string };
}

/** How a take is finished automatically (see lib/reel). */
export interface ReelOptions {
  /** Use transcript-timed Motion 19 graphics on full or light edits. */
  motion19?: boolean;
  /** "ai": the AI edits everything (effects, caption style, colour, sound). "light": a few effects. "captions": captions only. */
  edit?: "ai" | "light" | "captions";
  /** "auto": the AI picks. */
  captionsStyle: "auto" | "shadow" | "clean" | "bold" | "pill" | "grey" | "none";
  trimPauses: boolean;
  /** Placed automatically from the words: "pop-word", "lean-in", "slow-push", "spotlight", "grade:warm" (cool, pop, bw, moody). */
  effects: string[];
  /** A clip of a long recording: only this range (seconds into the recording) is edited. */
  clip?: { start: number; end: number };
  /** Deliver a vertical 9:16 short, reframed around the speaker. */
  vertical?: boolean;
}

export interface RenderedVideo {
  id: string;
  url: string;
  durationSec: number;
  sizeBytes?: number;
  width?: number;
  height?: number;
  aspect: "9:16" | "16:9";
  renderedAt: string;
  /** This file is the render with the cover added at the start; `plain` is the render from Edit. */
  withCover?: { coverId: string; introSec: number; plain: { id: string; url: string; durationSec: number; sizeBytes?: number } };
}

export interface StoredTake {
  sourceId: string;
  url: string;
  mimeType: string;
  durationSec: number;
  width: number;
  height: number;
  recordedAt: string;
}

export interface CoverImage {
  /** Media id in platform storage. */
  id: string;
  url: string;
  headline: string;
  template: string;
  /** Palette id ("brand" = the advisor's own color). Older covers don't have one: the layout's default. */
  palette?: string;
  /** The highlighted word(s) and the small label above the headline, so the editor reopens as saved. */
  accent?: string;
  kicker?: string;
  /** Which photo: a frame id ("f123") or a headshot ("h-<id>"). */
  still?: string;
  /** When the photo is a frame of the take: where it is, so networks that pick a frame can match. */
  frameMs?: number;
  createdAt: string;
}

export interface PostRecord {
  platform: PlatformId;
  channel: string;
  caption: string;
  disclosureVersion: string;
  at: string;
  how: "buffer-now" | "buffer-scheduled" | "buffer-queue" | "buffer-draft" | "manual" | "team" | "direct";
}

export interface Platform {
  id: PlatformId;
  label: string;
  short: string;
  aspect: "9:16" | "16:9" | "1:1 / 4:5";
  preferredFormat: VideoFormat;
  titleLimit?: number;
  descLimit: number;
  hashtagLimit?: number;
  maxFileMB: number;
  customThumbnail: boolean;
  connected: boolean;
  handle?: string;
}

/** A social post that isn't a video: words only, or words with a picture. */
export type PostKind = "text" | "image";
export type PostAspect = "1:1" | "4:5" | "16:9";
/** Where text and image posts can go (TikTok and YouTube take video only). */
export const POST_PLATFORMS = ["linkedin", "facebook", "instagram", "x"] as const satisfies readonly PlatformId[];
export type PostPlatform = (typeof POST_PLATFORMS)[number];

export interface PostCopy {
  strategy?: import("./posts/strategy").Format;
  review?: string;
  platform: PostPlatform;
  /** The post itself, without hashtags or disclosure (added when it goes out). */
  text: string;
  hashtags: string[];
}

export interface PostImage {
  /** Media id. */
  id: string;
  url: string;
  /** "graphic": a headline graphic, over a picture (baseId) or on its own card. */
  source: "upload" | "ai" | "graphic";
  /** The scene asked for, for AI images. */
  scene?: string;
  aspect?: PostAspect;
  /** For a graphic over a picture: that picture's media id. */
  baseId?: string;
  /** The words on a graphic. */
  headline?: string;
  /** A chart or figure graphic (an infographic), not a headline card. */
  infographic?: boolean;
}

export interface PostDraft {
  id: string;
  topic: string;
  /** The video this post was made from, if any: the writer works from its script. */
  fromVideoId?: string;
  kind: PostKind;
  platforms: PostPlatform[];
  copy: PostCopy[];
  /** The chosen picture (image posts). */
  image?: PostImage;
  /** Pictures made or uploaded for this post, newest first, to pick from. */
  images?: PostImage[];
  /** Claude's suggestion for the picture. */
  imageIdea?: string;
  /** The headline for this post's graphic (suggested by Claude, edited by the advisor). */
  graphicHeadline?: string;
  /** Infographic plans for this post (kept so they aren't asked for again). */
  infographics?: import("./posts/infographic-spec").Infographic[];
  /** When the plan has it going out (local date and time): the default when scheduling. */
  plannedFor?: string;
  status: "draft" | "scheduled" | "published";
  scheduledFor?: string;
  publishedAt?: string;
  createdAt: string;
  updatedAt: string;
}

export interface AdvisorProfile {
  /** Default for new takes and clips. Existing videos keep their own settings. */
  motion19?: boolean;
  weeklyPostMix?: Record<import("./posts/strategy").Format, number>;
  name: string;
  credentials: string;
  firm: string;
  title: string;
  crd: string;
  email: string;
  city: string;
  bio: string;
  niche: string;
  idealClient: string;
  tone: { formalConversational: number; cautiousBold: number };
  opinions: string[];
  sampleWriting: string;
  brandColors: string[];
  /** Uploaded photos (url set) are used on covers; pose-only entries are legacy placeholders. */
  headshots: { id: string; label: string; pose: Pose; url?: string }[];
  /** The advisor's own b-roll (photos, clips) and music, used by edit styles. */
  library?: LibraryItem[];
  disclosures: DisclosureVersion[];
  /** Booking page (Calendly, Google, Microsoft Bookings…): added to post captions and the end card's call to action. */
  calendarUrl?: string;
  /** The AI photo set made from the headshots: the advisor in varied expressions, outfits and settings, for covers. */
  photoSet?: PhotoSetItem[];
  /** What goes on covers: the AI photo set, real photos only (video frames, headshots), or no photo (words and graphics). Unset: not chosen yet. */
  coverPhotos?: CoverPhotos;
  /** Titles of ideas suggested before angles were tracked (read only). */
  ideaHistory?: string[];
  /** Every idea suggested so far (newest last): a subject can come back through a new angle, never the same one. */
  ideaLog?: { title: string; subject?: string; angle?: string }[];
  /** How much the advisor means to publish, and when they record and post (see lib/plan). */
  goals?: PostingGoals;
  /** How the content plan makes AI videos (the AI twin's script limit). */
  planAi?: { maxWords: number; rotateLooks?: boolean };
  /** The advisor's time zone (IANA, from their browser), so reminders arrive on their record day. */
  timezone?: string;
}

export type CoverPhotos = "ai" | "real" | "none";

export interface PhotoSetItem {
  /** Media id. */
  id: string;
  url: string;
  /** Which look it was made as (CLONE_LOOKS). */
  look: string;
  label: string;
  /** Where the face is, 0–1 (found by Gemini when made). */
  face?: { x: number; y: number; w: number; h: number } | null;
  createdAt: string;
}

export interface LibraryItem {
  id: string;
  url: string;
  kind: "broll" | "music";
  /** MIME type, e.g. video/mp4, image/jpeg, audio/mpeg */
  type: string;
  label: string;
  addedAt: string;
}

export interface DisclosureVersion {
  id: string;
  version: string;
  label: string;
  text: string;
  updatedAt: string;
  updatedBy: string;
  active: boolean;
}

/** The advisor's publishing goals: what accountability on Home and the Plan page measure against. */
export interface PostingGoals {
  videosPerWeek: number;
  postsPerWeek: number;
  /** Day of the week they batch-record (0 Sunday … 6 Saturday). */
  recordDay: number;
  /** Days of the week videos and posts go out. */
  videoDays: number[];
  postDays: number[];
  /** Email a reminder on record day (unset: on). */
  emailReminder?: boolean;
}

/** One thing on the content calendar: a video or a post planned for a day. */
export interface PlanItem {
  id: string;
  /** Local date, YYYY-MM-DD. */
  date: string;
  kind: "video" | "post";
  title: string;
  subject?: string;
  angle?: string;
  category?: Category;
  outline?: string[];
  format?: VideoFormat;
  postKind?: PostKind;
  /** Set once it's started: the video or post made from it. */
  videoId?: string;
  postId?: string;
  /** Videos: filmed by the advisor, or made as an AI video. Unset: not decided yet. */
  make?: "film" | "ai";
  /** The AI video being made for it. */
  aiJobId?: string;
  /** Renom getting it ready (writing, the picture, the AI video), or what went wrong. */
  prep?: "working" | "done" | "error";
  prepError?: string;
  /** Put on the calendar by the team as part of a content campaign (see lib/campaigns). */
  campaignId?: string;
  campaignName?: string;
  /** The plan revision that added it (campaign publishing), so an open tab with an older plan keeps it. */
  rev?: number;
  createdAt: string;
}
