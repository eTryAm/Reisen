"use client";

import * as React from "react";
import Link from "next/link";
import { Building2, Lock, Mail } from "lucide-react";
import { ReisenLogo } from "@/components/shared/ReisenLogo";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { useProviderLogin } from "@/hooks/useAuth";

export default function ProviderAuthPage() {
  const loginMut = useProviderLogin();
  const [identifier, setIdentifier] = React.useState("");
  const [password, setPassword] = React.useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await loginMut.mutateAsync({
      identifier: identifier.trim(),
      password,
    });
  };

  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-surface-secondary p-4">
      <div className="mb-6">
        <Link href="/">
          <ReisenLogo size="md" badge="Partner Portal" />
        </Link>
      </div>

      <Card className="w-full max-w-md">
        <CardHeader className="text-center">
          <div className="mx-auto mb-2 flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-100 text-brand-600">
            <Building2 className="h-6 w-6" />
          </div>
          <CardTitle>Car Rental Partner Sign In</CardTitle>
          <CardDescription>
            Sign in with the credentials set via your Reisen Admin activation invite.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-5">
          <form onSubmit={handleSubmit} className="space-y-4">
            <Input
              label="Registered Email or Mobile Number"
              required
              leftIcon={<Mail className="h-4 w-4" />}
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              placeholder="ops@agency.in or 9876543210"
            />
            <Input
              label="Password"
              type="password"
              required
              leftIcon={<Lock className="h-4 w-4" />}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
            />
            <Button type="submit" size="lg" className="w-full" isLoading={loginMut.isPending}>
              Sign In to Partner Dashboard
            </Button>
          </form>

          <div className="border-t border-surface-border pt-4 text-center text-xs text-text-secondary space-y-2">
            <p>
              New agency or fleet owner?{" "}
              <Link href="/provider/apply" className="font-semibold text-brand-600 hover:underline">
                Apply to become a Reisen Partner
              </Link>
            </p>
            <p>
              Looking to rent a car?{" "}
              <Link href="/cars" className="font-medium text-text-primary hover:underline">
                Browse Rent a Car Marketplace →
              </Link>
            </p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
