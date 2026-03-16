import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

const css = fs.readFileSync(path.join(__dirname, "../app/globals.css"), "utf-8");

describe("Design Tokens", () => {
  // Spacing tokens
  const spacingTokens = [
    "--space-1",
    "--space-2",
    "--space-3",
    "--space-4",
    "--space-5",
    "--space-6",
    "--space-8",
    "--space-10",
  ];
  it.each(spacingTokens)("defines %s in :root", (token) => {
    expect(css).toContain(token);
  });

  // Typography size tokens
  const typographySizeTokens = [
    "--text-xs",
    "--text-sm",
    "--text-base",
    "--text-lg",
    "--text-xl",
    "--text-2xl",
  ];
  it.each(typographySizeTokens)("defines %s in :root", (token) => {
    expect(css).toContain(token);
  });

  // Font weight tokens
  const fontWeightTokens = [
    "--font-normal",
    "--font-medium",
    "--font-semibold",
    "--font-bold",
  ];
  it.each(fontWeightTokens)("defines %s in :root", (token) => {
    expect(css).toContain(token);
  });

  // Line height tokens
  const lineHeightTokens = [
    "--leading-tight",
    "--leading-normal",
    "--leading-relaxed",
  ];
  it.each(lineHeightTokens)("defines %s in :root", (token) => {
    expect(css).toContain(token);
  });

  // Surface tokens
  it("defines --surface-page in :root", () => {
    expect(css).toContain("--surface-page");
  });
  it("defines --surface-card in :root", () => {
    expect(css).toContain("--surface-card");
  });
  it("defines --surface-sidebar in :root", () => {
    expect(css).toContain("--surface-sidebar");
  });
  it("defines --surface-muted in :root", () => {
    expect(css).toContain("--surface-muted");
  });

  // Sentiment tokens
  const sentimentTokens = [
    "--sentiment-positive",
    "--sentiment-neutral",
    "--sentiment-negative",
    "--sentiment-frustrated",
    "--sentiment-improving",
    "--sentiment-escalating",
    "--sentiment-stable",
  ];
  it.each(sentimentTokens)("defines %s in :root", (token) => {
    expect(css).toContain(token);
  });

  // Priority tokens
  const priorityTokens = [
    "--priority-high",
    "--priority-medium",
    "--priority-low",
  ];
  it.each(priorityTokens)("defines %s in :root", (token) => {
    expect(css).toContain(token);
  });

  // @theme inline — sentiment color mappings
  const themeInlineSentimentTokens = [
    "--color-sentiment-positive",
    "--color-sentiment-neutral",
    "--color-sentiment-negative",
    "--color-sentiment-frustrated",
  ];
  it.each(themeInlineSentimentTokens)(
    "exposes %s in @theme inline block",
    (token) => {
      expect(css).toContain(token);
    }
  );

  // @theme inline — priority color mappings
  const themeInlinePriorityTokens = [
    "--color-priority-high",
    "--color-priority-medium",
    "--color-priority-low",
  ];
  it.each(themeInlinePriorityTokens)(
    "exposes %s in @theme inline block",
    (token) => {
      expect(css).toContain(token);
    }
  );

  // Existing tokens must remain unchanged
  it("preserves existing --background token", () => {
    expect(css).toContain("--background: oklch(0.99 0.002 260)");
  });
  it("preserves existing --primary token", () => {
    expect(css).toContain("--primary: oklch(0.51 0.18 264)");
  });
  it("preserves existing --chart-1 token", () => {
    expect(css).toContain("--chart-1: oklch(0.51 0.18 264)");
  });
  it("preserves existing --radius token", () => {
    expect(css).toContain("--radius: 0.5rem");
  });

  // Pitfall 4: no --spacing-{n} in @theme inline
  it("does NOT contain --spacing- entries in @theme inline (Pitfall 4)", () => {
    // Extract @theme inline block
    const themeMatch = css.match(/@theme inline \{([\s\S]*?)\}/);
    expect(themeMatch).not.toBeNull();
    const themeBlock = themeMatch![1];
    expect(themeBlock).not.toContain("--spacing-");
  });
});
