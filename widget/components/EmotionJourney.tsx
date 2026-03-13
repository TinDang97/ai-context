"use client";

import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import type { SentimentResult } from "@/lib/types";

interface EmotionJourneyProps {
  journey: Array<SentimentResult & { messageIndex: number }>;
}

const dotColor: Record<SentimentResult["label"], string> = {
  positive: "bg-green-500",
  neutral: "bg-yellow-400",
  negative: "bg-orange-500",
  frustrated: "bg-red-500",
};

const labelAbbrev: Record<SentimentResult["label"], string> = {
  positive: "pos",
  neutral: "neu",
  negative: "neg",
  frustrated: "fru",
};

export function EmotionJourney({ journey }: EmotionJourneyProps) {
  return (
    <Card>
      <CardHeader className="pb-2 pt-3 px-3">
        <CardTitle className="text-sm">Emotion Journey</CardTitle>
      </CardHeader>
      <CardContent className="px-3 pb-3">
        <div className="flex items-center">
          {journey.map((point, idx) => (
            <div key={idx} className="flex items-center">
              {/* Dot + labels column */}
              <div className="flex flex-col items-center gap-0.5">
                <span className="text-[10px] leading-none text-muted-foreground">
                  {labelAbbrev[point.label]}
                </span>
                <div
                  className={`w-3 h-3 rounded-full ${dotColor[point.label]} shrink-0`}
                  title={`msg ${point.messageIndex}: ${point.label} (${point.trend})`}
                />
                <span className="text-[10px] leading-none text-muted-foreground">
                  {point.messageIndex}
                </span>
              </div>
              {/* Connecting line — not after last dot */}
              {idx < journey.length - 1 && (
                <div className="h-0.5 w-6 bg-muted-foreground/30 shrink-0" />
              )}
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
