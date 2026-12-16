import React, { useState } from 'react';
import { Check, Copy } from 'lucide-react';

interface Segment {
  kind: 'text' | 'code';
  lang: string;
  body: string;
}

function parseSegments(markdown: string): Segment[] {
  const regex = /```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```/g;
  const segments: Segment[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = regex.exec(markdown)) !== null) {
    if (match.index > lastIndex) {
      const prose = markdown.slice(lastIndex, match.index).trim();
      if (prose) {
        segments.push({ kind: 'text', lang: '', body: prose });
      }
    }
    segments.push({
      kind: 'code',
      lang: match[1].trim() || 'code',
      body: match[2].replace(/\n+$/, ''),
    });
    lastIndex = regex.lastIndex;
  }

  if (lastIndex < markdown.length) {
    const trailing = markdown.slice(lastIndex).trim();
    if (trailing) {
      segments.push({ kind: 'text', lang: '', body: trailing });
    }
  }

  // Handle unclosed streaming code fence gracefully
  if (segments.length === 0 && markdown.trim()) {
    const openFence = markdown.match(/```([a-zA-Z0-9_+-]*)\n([\s\S]*)$/);
    if (openFence && openFence.index !== undefined) {
      const before = markdown.slice(0, openFence.index).trim();
      if (before) {
        segments.push({ kind: 'text', lang: '', body: before });
      }
      segments.push({
        kind: 'code',
        lang: openFence[1].trim() || 'code',
        body: openFence[2],
      });
    } else {
      segments.push({ kind: 'text', lang: '', body: markdown });
    }
  }

  return segments;
}

function renderInlineFormatting(text: string): React.ReactNode[] {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('`') && part.endsWith('`') && part.length >= 2) {
      return (
        <code
          key={idx}
          className="rounded bg-[#0B1120] px-1.5 py-0.5 font-mono text-[13px] text-slate-200 border border-[#263248]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith('**') && part.endsWith('**') && part.length >= 4) {
      return (
        <strong key={idx} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function CodeBlock({ lang, code }: { lang: string; code: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Fallback ignored if clipboard permissions are restricted
    }
  };

  return (
    <div className="my-3 overflow-hidden rounded-lg border border-[#263248] bg-[#0B1120]">
      <div className="flex items-center justify-between border-b border-[#263248] bg-[#131C2E] px-3.5 py-2">
        <span className="font-mono text-xs font-medium text-slate-400">{lang}</span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#2E3C57] bg-[#1B263B] px-2.5 py-1 text-xs font-medium text-slate-200 transition-colors hover:bg-[#25334F] whitespace-nowrap shrink-0 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
        >
          {copied ? (
            <>
              <Check className="h-3.5 w-3.5 text-emerald-400" />
              <span>Copied</span>
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5 text-slate-400" />
              <span>Copy Code</span>
            </>
          )}
        </button>
      </div>
      <pre className="overflow-x-auto p-4 font-mono text-[13px] leading-relaxed text-slate-200">
        <code>{code}</code>
      </pre>
    </div>
  );
}

export function MarkdownMessage({ content }: { content: string }) {
  const segments = parseSegments(content);

  return (
    <div className="space-y-2.5 text-[15px] leading-relaxed text-slate-200">
      {segments.map((seg, idx) =>
        seg.kind === 'code' ? (
          <CodeBlock key={idx} lang={seg.lang} code={seg.body} />
        ) : (
          <div key={idx} className="space-y-2 whitespace-pre-wrap">
            {seg.body.split('\n\n').map((para, pIdx) => (
              <p key={pIdx}>{renderInlineFormatting(para)}</p>
            ))}
          </div>
        )
      )}
    </div>
  );
}
