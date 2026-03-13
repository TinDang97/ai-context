import { MockDashboard } from "@/components/MockDashboard";

export default function MockPage() {
  return (
    <main className="min-h-screen bg-gray-100 flex flex-col items-center justify-start pt-8 px-4">
      <p className="text-sm text-muted-foreground mb-4">Mock Dashboard Preview</p>
      <MockDashboard />
    </main>
  );
}
