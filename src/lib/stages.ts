import { Lightbulb, ScrollText, Video, Send, MonitorPlay, type LucideIcon } from "lucide-react";
import type { StageId } from "./types";

export interface StageDef {
  id: StageId;
  label: string;
  icon: LucideIcon;
  /** Shown under the step title in the studio. */
  prompt: string;
}

export const STAGES: StageDef[] = [
  { id: "idea", label: "Idea", icon: Lightbulb, prompt: "What do you want to talk about?" },
  { id: "script", label: "Script", icon: ScrollText, prompt: "Your words, sharpened." },
  { id: "record", label: "Record", icon: Video, prompt: "Read it like you mean it." },
  { id: "review", label: "Review", icon: MonitorPlay, prompt: "Watch it once. Then post." },
  { id: "post", label: "Post", icon: Send, prompt: "Download it, copy the post, done." },
];

/**
 * There's no Edit step any more: a take is finished automatically and goes
 * straight to Review. "edit" is still a stage older videos (and clips cut from
 * a long video) can be at; it counts as Review.
 */
export const stageIndex = (id: StageId) => STAGES.findIndex((s) => s.id === (id === "edit" ? "review" : id));
export const getStage = (id: StageId) => STAGES[stageIndex(id)];
export const isStageId = (v: string): v is StageId => v === "edit" || STAGES.some((s) => s.id === v);
