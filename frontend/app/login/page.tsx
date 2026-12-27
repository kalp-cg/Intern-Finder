const ERRORS: Record<string, string> = {
  denied: "This account is not allowed. Only the owner can log in.",
  expired: "That login link has expired. Please try again.",
  google: "Google could not confirm your login. Please try again.",
  setup: "Google login is not set up. Use the email link instead.",
  mail: "Could not send the email. Check SMTP_USER and SMTP_PASSWORD.",
};

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ error?: string; sent?: string }> }) {
  const { error, sent } = await searchParams;
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center px-6">
      <h1 className="text-2xl font-semibold">JobPilot</h1>
      <p className="mt-2 text-sm text-ink-2">A private job application assistant.</p>
      {error && (
        <p role="alert" className="mt-6 rounded-md border border-line-strong bg-surface p-3 text-sm">
          {ERRORS[error] ?? "Login failed. Please try again."}
        </p>
      )}
      {sent && (
        <p role="status" className="mt-6 rounded-md border border-line-strong bg-surface p-3 text-sm">
          Check the owner&apos;s Gmail. The link works for 5 minutes.
        </p>
      )}
      <form action="/api/auth/email-link" method="post">
        <button className="btn btn-primary mt-6 min-h-11 w-full">Email me a login link</button>
      </form>
    </main>
  );
}
