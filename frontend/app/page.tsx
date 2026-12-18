"use client";

import { useEffect, useState } from "react";

export default function Home() {
  const [status, setStatus] = useState("checking…");

  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then((d) => setStatus(d.status))
      .catch(() => setStatus("backend unreachable"));
  }, []);

  return (
    <main className="mx-auto max-w-3xl p-8">
      <h1 className="text-2xl font-bold">SpreadLab</h1>
      <p className="mt-2 text-slate-400">Options spread backtester (scaffold).</p>
      <p className="mt-4 text-sm">
        Backend: <span className="font-mono text-sky-400">{status}</span>
      </p>
    </main>
  );
}
