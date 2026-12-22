"use client";

import { useState } from "react";
import { Check, Copy, Terminal } from "lucide-react";

export function CodeBlock({ code, title, language = "bash" }: { code: string; title?: string; language?: string }) {
  const [copied, setCopied] = useState(false);
  const [failed, setFailed] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setFailed(false);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setFailed(true);
    }
  };

  return (
    <div className="code-frame">
      <div className="code-toolbar">
        <span><Terminal size={15} />{title || language}</span>
        <button type="button" onClick={handleCopy} aria-label={copied ? "Copied to clipboard" : "Copy code"}>
          {copied ? <Check size={15} /> : <Copy size={15} />}{copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre><code>{code}</code></pre>
      {failed && <div className="copy-error" role="status">Copy is unavailable. Select the code to copy it.</div>}
    </div>
  );
}
