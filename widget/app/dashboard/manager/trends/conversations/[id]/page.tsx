"use client";

import { use } from "react";
import Link from "next/link";
import { ChevronLeft } from "lucide-react";
import { useConversationDetail } from "@/hooks/useConversationDetail";
import { ConversationDetailPanel } from "@/components/manager/conversations/ConversationDetailPanel";

interface ConversationDetailPageProps {
  params: Promise<{ id: string }>;
}

export default function ConversationDetailPage({ params }: ConversationDetailPageProps) {
  const { id } = use(params);
  const { data, loading, error } = useConversationDetail(id);

  return (
    <div className="p-6 max-w-3xl mx-auto overflow-y-auto h-full">
      {/* Back navigation */}
      <div className="mb-4">
        <Link
          href="/dashboard/manager/trends"
          className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground transition-colors"
        >
          <ChevronLeft className="h-4 w-4" />
          Back to Trends
        </Link>
      </div>

      {/* Loading skeleton */}
      {loading && (
        <div className="space-y-4">
          <div className="h-24 rounded-lg bg-muted animate-pulse" />
          <div className="h-16 rounded-lg bg-muted animate-pulse" />
          <div className="h-32 rounded-lg bg-muted animate-pulse" />
          <div className="h-48 rounded-lg bg-muted animate-pulse" />
        </div>
      )}

      {/* Error state */}
      {!loading && error && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 p-6 text-center">
          <p className="text-sm text-destructive font-medium">
            Failed to load conversation
          </p>
          <p className="text-xs text-muted-foreground mt-1">{error}</p>
        </div>
      )}

      {/* Detail panel */}
      {!loading && !error && data && (
        <ConversationDetailPanel detail={data} />
      )}
    </div>
  );
}
