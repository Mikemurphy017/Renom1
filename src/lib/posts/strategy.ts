export const formats = {
  tweet: {
    title: "Tweet-Style Posts",
    min: 15,
    max: 60,
    goal: "Attention & Engagement",
    description: "Make your prospects stop scrolling and think differently.",
  },
  authority: {
    title: "Authority Posts",
    min: 100,
    max: 250,
    goal: "Credibility & Education",
    description: "Demonstrate your expertise by revealing what your prospects may be overlooking.",
  },
  conversion: {
    title: "Conversion Posts",
    min: 75,
    max: 150,
    goal: "Lead Generation",
    description: "Give your ideal prospects a compelling reason to start a conversation.",
  },
};
export type Format = keyof typeof formats;
export const defaultMix: Record<Format, number> = { tweet: 3, authority: 1, conversion: 1 };
export const wordCount = (s: string) => s.match(/[\p{L}\p{N}]+(?:[’'.-][\p{L}\p{N}]+)*/gu)?.length ?? 0;

export function reviewNote(text: string) {
  return /\b(tax\w*|returns?|performance|risk|yield|gains?|deduct\w*|rollover|securities|Roth|IRA|estate)\b|[%$]/i.test(
    text,
  )
    ? "Check financial assumptions, qualifications and supporting sources with your compliance team."
    : "";
}
