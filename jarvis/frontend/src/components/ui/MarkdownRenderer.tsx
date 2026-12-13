import React, { useMemo, useState } from 'react';
import { Check, Copy } from 'lucide-react';

interface CodeBlockProps {
  code: string;
  language: string;
}

const KEYWORDS = new Set([
  'async', 'await', 'const', 'let', 'var', 'function', 'return', 'import', 'from', 'export',
  'default', 'class', 'interface', 'type', 'if', 'else', 'for', 'while', 'try', 'catch',
  'finally', 'throw', 'new', 'def', 'None', 'True', 'False', 'self', 'pass', 'with', 'as',
  'in', 'not', 'and', 'or', 'elif', 'SELECT', 'FROM', 'WHERE', 'GROUP', 'BY', 'ORDER',
  'LIMIT', 'AS', 'JOIN', 'ON', 'INSERT', 'UPDATE', 'DELETE', 'CREATE', 'TABLE', 'public',
  'private', 'readonly', 'extends', 'implements',
]);

function highlightLine(line: string): React.ReactNode[] {
  const tokenRegex =
    /(\/\/.*$|#.*$|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b)/gm;
  const parts: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let k = 0;

  while ((match = tokenRegex.exec(line)) !== null) {
    if (match.index > lastIndex) {
      parts.push(line.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith('//') || token.startsWith('#')) {
      parts.push(<span key={k++} className="text-[#687387] italic">{token}</span>);
    } else if (token.startsWith('"') || token.startsWith("'") || token.startsWith('`')) {
      parts.push(<span key={k++} className="text-[#68c998]">{token}</span>);
    } else if (/^\d/.test(token)) {
      parts.push(<span key={k++} className="text-[#e5b567]">{token}</span>);
    } else if (KEYWORDS.has(token)) {
      parts.push(<span key={k++} className="text-[#38d2f4] font-medium">{token}</span>);
    } else {
      parts.push(token);
    }
    lastIndex = match.index + token.length;
  }
  if (lastIndex < line.length) {
    parts.push(line.slice(lastIndex));
  }
  return parts;
}

function CodeBlock({ code, language }: CodeBlockProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  const lines = useMemo(() => code.split('\n'), [code]);

  return (
    <div className="my-2.5 rounded-lg border border-[var(--j-border)] bg-[#07090d] overflow-hidden">
      <div className="flex items-center justify-between px-3 py-1.5 border-b border-[var(--j-border)] bg-[var(--j-rail)] text-[11px]">
        <span className="font-mono text-[var(--j-muted)]">{language || 'text'}</span>
        <button
          type="button"
          onClick={() => void handleCopy()}
          className="inline-flex items-center gap-1 text-[var(--j-slate)] hover:text-[var(--j-ice)] transition-colors cursor-pointer"
          aria-label="Copy code block"
        >
          {copied ? <Check size={12} className="text-[var(--j-success)]" /> : <Copy size={12} />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="p-3 overflow-x-auto text-[12px] leading-relaxed font-mono text-[var(--j-ice)]">
        <code>
          {lines.map((line, i) => (
            <div key={i} className="table-row">
              <span className="table-cell pr-3 select-none text-right text-[10px] text-[var(--j-muted)]/60 tabular-nums">
                {i + 1}
              </span>
              <span className="table-cell whitespace-pre">{highlightLine(line)}</span>
            </div>
          ))}
        </code>
      </pre>
    </div>
  );
}

function renderInline(text: string): React.ReactNode[] {
  const inlineRegex =
    /(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*|\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)|\[(?:C?\d+)\])/g;
  const out: React.ReactNode[] = [];
  let last = 0;
  let m: RegExpExecArray | null;
  let key = 0;

  while ((m = inlineRegex.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith('`')) {
      out.push(
        <code
          key={key++}
          className="px-1.5 py-0.5 rounded bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-[11px] text-[var(--j-cyan)]"
        >
          {tok.slice(1, -1)}
        </code>
      );
    } else if (tok.startsWith('**')) {
      out.push(
        <strong key={key++} className="font-semibold text-[var(--j-ice)]">
          {tok.slice(2, -2)}
        </strong>
      );
    } else if (tok.startsWith('*')) {
      out.push(
        <em key={key++} className="italic text-[var(--j-ice)]/90">
          {tok.slice(1, -1)}
        </em>
      );
    } else if (m[2] && m[3]) {
      out.push(
        <a
          key={key++}
          href={m[3]}
          target="_blank"
          rel="noopener noreferrer"
          className="text-[var(--j-cyan)] underline decoration-[var(--j-cyan)]/40 hover:decoration-[var(--j-cyan)]"
        >
          {m[2]}
        </a>
      );
    } else if (/^\[C?\d+\]$/.test(tok)) {
      out.push(
        <span
          key={key++}
          className="inline-flex items-center px-1.5 py-0.2 mx-0.5 rounded bg-[var(--j-cyan)]/12 border border-[var(--j-cyan)]/30 font-mono text-[10px] text-[var(--j-cyan)]"
        >
          {tok}
        </span>
      );
    } else {
      out.push(tok);
    }
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function MarkdownRenderer({ content, className = '' }: { content: string; className?: string }) {
  const blocks = useMemo(() => {
    const result: Array<
      | { type: 'code'; language: string; code: string }
      | { type: 'text'; text: string }
    > = [];
    const fenceRegex = /```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g;
    let last = 0;
    let m: RegExpExecArray | null;
    while ((m = fenceRegex.exec(content)) !== null) {
      if (m.index > last) {
        result.push({ type: 'text', text: content.slice(last, m.index) });
      }
      result.push({ type: 'code', language: m[1] || 'text', code: m[2].replace(/\n$/, '') });
      last = m.index + m[0].length;
    }
    if (last < content.length) {
      result.push({ type: 'text', text: content.slice(last) });
    }
    return result;
  }, [content]);

  return (
    <div className={`space-y-2 text-[13px] leading-relaxed text-[var(--j-ice)]/95 max-w-[76ch] ${className}`}>
      {blocks.map((block, idx) => {
        if (block.type === 'code') {
          return <CodeBlock key={idx} code={block.code} language={block.language} />;
        }
        const lines = block.text.split('\n');
        const elements: React.ReactNode[] = [];
        let listItems: string[] = [];

        const flushList = (keyBase: string) => {
          if (listItems.length > 0) {
            elements.push(
              <ul key={keyBase} className="list-disc pl-5 space-y-1 text-[var(--j-ice)]/90">
                {listItems.map((item, j) => (
                  <li key={j}>{renderInline(item)}</li>
                ))}
              </ul>
            );
            listItems = [];
          }
        };

        lines.forEach((line, lineIdx) => {
          const trimmed = line.trim();
          if (!trimmed) {
            flushList(`ul-${idx}-${lineIdx}`);
            return;
          }
          if (/^[-*•]\s+/.test(trimmed)) {
            listItems.push(trimmed.replace(/^[-*•]\s+/, ''));
            return;
          }
          flushList(`ul-${idx}-${lineIdx}`);

          if (trimmed.startsWith('### ')) {
            elements.push(
              <h4 key={lineIdx} className="font-brand text-sm font-semibold text-[var(--j-ice)] pt-1">
                {renderInline(trimmed.slice(4))}
              </h4>
            );
          } else if (trimmed.startsWith('## ')) {
            elements.push(
              <h3 key={lineIdx} className="font-brand text-[15px] font-semibold text-[var(--j-ice)] pt-1.5">
                {renderInline(trimmed.slice(3))}
              </h3>
            );
          } else if (trimmed.startsWith('# ')) {
            elements.push(
              <h2 key={lineIdx} className="font-brand text-base font-semibold text-[var(--j-ice)] pt-2">
                {renderInline(trimmed.slice(2))}
              </h2>
            );
          } else if (trimmed.startsWith('> ')) {
            elements.push(
              <blockquote
                key={lineIdx}
                className="border-l-2 border-[var(--j-cyan)]/50 pl-3 py-0.5 text-[var(--j-slate)] italic"
              >
                {renderInline(trimmed.slice(2))}
              </blockquote>
            );
          } else if (/^---+$/.test(trimmed)) {
            elements.push(<hr key={lineIdx} className="border-[var(--j-border)] my-2" />);
          } else {
            elements.push(
              <p key={lineIdx} className="whitespace-pre-wrap break-words">
                {renderInline(line)}
              </p>
            );
          }
        });
        flushList(`ul-end-${idx}`);
        return <React.Fragment key={idx}>{elements}</React.Fragment>;
      })}
    </div>
  );
}
