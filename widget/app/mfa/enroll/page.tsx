"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Loader2 } from "lucide-react";
import { createClient } from "@/lib/supabase/client";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface TotpFactor {
  factorId: string;
  qrCode: string;
  secret: string;
}

export default function MfaEnrollPage() {
  const router = useRouter();
  const [factor, setFactor] = useState<TotpFactor | null>(null);
  const [totpCode, setTotpCode] = useState("");
  const [loading, setLoading] = useState<"enroll" | "verify" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const supabase = createClient();

  useEffect(() => {
    enrollTotp();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function enrollTotp() {
    setLoading("enroll");
    setError(null);
    try {
      const { data, error } = await supabase.auth.mfa.enroll({
        factorType: "totp",
        friendlyName: "Authenticator App",
      });
      if (error) {
        setError(error.message);
      } else {
        setFactor({
          factorId: data.id,
          qrCode: data.totp.qr_code,
          secret: data.totp.secret,
        });
      }
    } finally {
      setLoading(null);
    }
  }

  async function handleVerify(e: React.FormEvent) {
    e.preventDefault();
    if (!factor) return;
    setError(null);
    setLoading("verify");
    try {
      const { data: challenge, error: challengeError } =
        await supabase.auth.mfa.challenge({ factorId: factor.factorId });
      if (challengeError) {
        setError(challengeError.message);
        return;
      }
      const { error: verifyError } = await supabase.auth.mfa.verify({
        factorId: factor.factorId,
        challengeId: challenge.id,
        code: totpCode,
      });
      if (verifyError) {
        setError(verifyError.message);
      } else {
        router.push("/dashboard?mfa=enabled");
      }
    } finally {
      setLoading(null);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>Enable two-factor authentication</CardTitle>
          <CardDescription>
            Scan the QR code with your authenticator app, then enter the 6-digit
            code to verify.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          {loading === "enroll" && (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="size-8 animate-spin text-muted-foreground" />
            </div>
          )}

          {factor && (
            <>
              <div className="flex justify-center">
                <img
                  src={factor.qrCode}
                  alt="TOTP QR code — scan with your authenticator app"
                  className="size-40 rounded-lg border"
                />
              </div>
              <div className="flex flex-col gap-1">
                <p className="text-xs text-muted-foreground text-center">
                  Can&apos;t scan? Enter this key manually:
                </p>
                <code className="text-xs bg-muted rounded px-2 py-1 text-center font-mono break-all">
                  {factor.secret}
                </code>
              </div>
              <form onSubmit={handleVerify} className="flex flex-col gap-3">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="totp-code">Verification code</Label>
                  <Input
                    id="totp-code"
                    type="text"
                    inputMode="numeric"
                    pattern="[0-9]{6}"
                    placeholder="000000"
                    maxLength={6}
                    value={totpCode}
                    onChange={(e) =>
                      setTotpCode(e.target.value.replace(/\D/g, ""))
                    }
                    required
                    disabled={loading === "verify"}
                    autoComplete="one-time-code"
                  />
                </div>
                {error && (
                  <p className="text-sm text-destructive" role="alert">
                    {error}
                  </p>
                )}
                <Button
                  type="submit"
                  className="w-full"
                  disabled={loading !== null || totpCode.length !== 6}
                >
                  {loading === "verify" ? (
                    <Loader2 className="size-4 animate-spin" />
                  ) : null}
                  Verify and enable
                </Button>
              </form>
            </>
          )}

          {error && loading === null && !factor && (
            <div className="flex flex-col gap-2">
              <p className="text-sm text-destructive" role="alert">
                {error}
              </p>
              <Button
                variant="outline"
                onClick={enrollTotp}
                disabled={loading !== null}
              >
                Retry
              </Button>
            </div>
          )}

          <Link href="/dashboard">
            <Button variant="ghost" className="w-full">
              Skip for now
            </Button>
          </Link>
        </CardContent>
      </Card>
    </div>
  );
}
