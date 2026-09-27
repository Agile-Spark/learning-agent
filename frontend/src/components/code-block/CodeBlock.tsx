'use client';

import type { ComponentPropsWithRef, CSSProperties, ReactNode } from 'react';
import {
  createContext,
  use,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import {
  AnimatePresence,
  domAnimation,
  LazyMotion,
  useReducedMotion,
} from 'motion/react';
import * as m from 'motion/react-m';
import { codeToTokens, type ThemedToken } from 'shiki';
import { codeBlockVariants } from '@/components/code-block/code-block.styles';
import { Check, Copy } from '@/components/icons/Icons';
import { composeSlotClassName } from '@/components/utils/compose';
import { Button } from '@heroui/react';

// ── Types ────────────────────────────────────────────────────────────────────

export interface CodeBlockRootProps extends ComponentPropsWithRef<'div'> {
  children: ReactNode;
}

export interface CodeBlockHeaderProps extends ComponentPropsWithRef<'div'> {
  children: ReactNode;
}

export interface CodeBlockCodeProps extends ComponentPropsWithRef<'div'> {
  code: string;
  darkTheme?: string;
  language?: string;
  theme?: string;
}

export interface CodeBlockCopyButtonProps {
  code: string;
  'aria-label'?: string;
  className?: string;
}

export type CodeBlockProps = CodeBlockRootProps;

// ── Context ──────────────────────────────────────────────────────────────────

interface CodeBlockContextValue {
  slots?: ReturnType<typeof codeBlockVariants>;
}

const CodeBlockContext = createContext<CodeBlockContextValue>({});

// ── Token helpers ────────────────────────────────────────────────────────────

function tokenStyle(token: ThemedToken): CSSProperties | undefined {
  const style: CSSProperties = {};
  if (token.color) style.color = token.color;
  if (token.bgColor) style.backgroundColor = token.bgColor;
  if (token.fontStyle) {
    if (token.fontStyle & 1) style.fontStyle = 'italic';
    if (token.fontStyle & 2) style.fontWeight = 'bold';
    const decorations: string[] = [];
    if (token.fontStyle & 4) decorations.push('underline');
    if (token.fontStyle & 8) decorations.push('line-through');
    if (decorations.length) style.textDecoration = decorations.join(' ');
  }
  for (const [key, value] of Object.entries(token.htmlStyle ?? {})) {
    if (key === 'background-color') style.backgroundColor = value;
    else if (key === 'font-style')
      style.fontStyle = value as CSSProperties['fontStyle'];
    else if (key === 'font-weight') style.fontWeight = value;
    else if (key === 'text-decoration') style.textDecoration = value;
    else (style as Record<string, string>)[key] = value;
  }
  return Object.keys(style).length ? style : undefined;
}

function parseRootStyle(
  cssText: string | false | undefined
): CSSProperties | undefined {
  if (!cssText) return undefined;
  const style: CSSProperties = {};
  for (const part of cssText.split(';')) {
    const index = part.indexOf(':');
    if (index < 1) continue;
    (style as Record<string, string>)[part.slice(0, index)] = part.slice(
      index + 1
    );
  }
  return style;
}

interface HighlightedTokens {
  key: string;
  result: {
    rootStyle?: string | false;
    themeName?: string;
    tokens: ThemedToken[][];
  };
}
// ── Components ───────────────────────────────────────────────────────────────

export const CodeBlockRoot = ({
  children,
  className,
  ...props
}: CodeBlockRootProps) => {
  const slots = useMemo(() => codeBlockVariants(), []);

  return (
    <CodeBlockContext value={{ slots }}>
      <div
        className={composeSlotClassName(slots?.base, className)}
        data-slot="code-block"
        {...props}
      >
        {children}
      </div>
    </CodeBlockContext>
  );
};

export const CodeBlockHeader = ({
  children,
  className,
  ...props
}: CodeBlockHeaderProps) => {
  const { slots } = use(CodeBlockContext);

  return (
    <div
      className={composeSlotClassName(slots?.header, className)}
      data-slot="code-block-header"
      {...props}
    >
      {children}
    </div>
  );
};

export const CodeBlockCode = ({
  className,
  code,
  darkTheme,
  language = 'plaintext',
  theme,
  ...props
}: CodeBlockCodeProps) => {
  const { slots } = use(CodeBlockContext);
  const lightTheme = theme ?? 'github-light';
  const resolvedDarkTheme = darkTheme ?? (theme ? undefined : 'github-dark');
  const cacheKey = `${language}:${lightTheme}:${resolvedDarkTheme ?? 'none'}:${code}`;
  const [highlighted, setHighlighted] = useState<HighlightedTokens | null>(
    null
  );

  useEffect(() => {
    let cancelled = false;

    async function highlight() {
      if (!code) {
        if (!cancelled) setHighlighted(null);
        return;
      }

      try {
        const result = resolvedDarkTheme
          ? await codeToTokens(code, {
              defaultColor: false,
              // Consumer-provided language string; Shiki accepts bundled + special langs.
              lang: language as never,
              themes: { dark: resolvedDarkTheme, light: lightTheme },
            })
          : await codeToTokens(code, {
              lang: language as never,
              theme: lightTheme,
            });

        if (!cancelled) setHighlighted({ key: cacheKey, result });
      } catch {
        if (!cancelled) setHighlighted(null);
      }
    }

    void highlight();

    return () => {
      cancelled = true;
    };
  }, [resolvedDarkTheme, code, cacheKey, language, lightTheme]);

  const composedClassName = composeSlotClassName(slots?.code, className);

  if (highlighted?.key === cacheKey) {
    const { result } = highlighted;
    return (
      <div className={composedClassName} data-slot="code-block-code" {...props}>
        <pre
          className={`shiki ${result.themeName ?? ''}`.trim()}
          style={parseRootStyle(result.rootStyle)}
          tabIndex={0}
        >
          <code>
            {result.tokens.map((line, lineIndex) => (
              // eslint-disable-next-line better-tailwindcss/no-unknown-classes
              <span className="line" key={lineIndex}>
                {line.map((token, tokenIndex) => (
                  <span
                    key={`${token.offset}-${tokenIndex}`}
                    style={tokenStyle(token)}
                  >
                    {token.content}
                  </span>
                ))}
                {lineIndex < result.tokens.length - 1 ? '\n' : null}
              </span>
            ))}
          </code>
        </pre>
      </div>
    );
  }

  return (
    <div className={composedClassName} data-slot="code-block-code" {...props}>
      <pre>
        <code>{code}</code>
      </pre>
    </div>
  );
};

export const CodeBlockCopyButton = ({
  'aria-label': ariaLabel = 'Copy code',
  className,
  code,
}: CodeBlockCopyButtonProps) => {
  const { slots } = use(CodeBlockContext);
  const [copied, setCopied] = useState(false);
  const timeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const prefersReducedMotion = useReducedMotion();

  useEffect(
    () => () => {
      if (timeoutRef.current !== null) clearTimeout(timeoutRef.current);
    },
    []
  );

  const motionProps = prefersReducedMotion
    ? {
        animate: { opacity: 1 },
        exit: { opacity: 0 },
        initial: { opacity: 0 },
        transition: { duration: 0.12 },
      }
    : {
        animate: { filter: 'blur(0px)', opacity: 1, scale: 1 },
        exit: { filter: 'blur(4px)', opacity: 0, scale: 0.25 },
        initial: { filter: 'blur(4px)', opacity: 0, scale: 0.25 },
        transition: { bounce: 0, duration: 0.3, type: 'spring' },
      };

  const IconComponent = copied ? Check : Copy;

  return (
    <Button
      isIconOnly
      aria-label={ariaLabel}
      className={composeSlotClassName(slots?.copyButton, className)}
      data-slot="code-block-copy-button"
      size="sm"
      variant="ghost"
      onPress={async () => {
        try {
          await navigator.clipboard.writeText(code);
          setCopied(true);
          if (timeoutRef.current !== null) clearTimeout(timeoutRef.current);
          timeoutRef.current = setTimeout(() => {
            setCopied(false);
            timeoutRef.current = null;
          }, 2000);
        } catch {
          // clipboard write failed — silently ignore
        }
      }}
    >
      <LazyMotion features={domAnimation}>
        <AnimatePresence initial={false} mode="popLayout">
          <m.span
            className="flex size-3.5 items-center justify-center"
            data-slot="code-block-copy-button-icon-motion"
            key={copied ? 'check' : 'copy'}
            {...(motionProps as any)}
          >
            <IconComponent className="size-3.5" />
          </m.span>
        </AnimatePresence>
      </LazyMotion>
    </Button>
  );
};
