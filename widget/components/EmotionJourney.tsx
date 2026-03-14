"use client";

import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import type { SentimentResult } from "@/lib/types";

interface EmotionJourneyProps {
  journey: Array<SentimentResult & { messageIndex: number }>;
}

const dotColor: Record<SentimentResult["label"], string> = {
  positive: "bg-green-500 dark:bg-green-400",
  neutral: "bg-amber-400 dark:bg-amber-300",
  negative: "bg-orange-500 dark:bg-orange-400",
  frustrated: "bg-red-500 dark:bg-red-400",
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
              <div className="flex flex-col items-center gap-0.5">
                <span className="text-[10px] leading-none text-muted-foreground">
                  {labelAbbrev[point.label]}
                </span>
                <div
                  className={`w-3.5 h-3.5 rounded-full ${dotColor[point.label]} shrink-0`}
                  title={`msg ${point.messageIndex}: ${point.label} (${point.trend})`}
                />
                <span className="text-[10px] leading-none text-muted-foreground">
                  {point.messageIndex}
                </span>
              </div>
              {idx < journey.length - 1 && (
                <div className="h-0.5 w-8 bg-border shrink-0" />
              )}
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
