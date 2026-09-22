'use client';

import {
  type RefObject,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from 'react';
import type { Position } from 'react-aria-components/TokenField';
import {
  tokenFieldPositionToDOMRange,
  TokenFieldValue,
} from 'react-aria-components/TokenField';
import { useControlledState } from '@react-stately/utils';

export { TokenFieldValue } from 'react-aria-components/TokenField';

const DEFAULT_TRIGGERS = ['@', '/'];

const escapeRegExp = (value: string) =>
  value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

const getTriggerKey = (match: { anchor: Position; trigger: string }) =>
  `${match.trigger}:${match.anchor.index}:${match.anchor.offset}`;

const noopSubscribe = () => {
  // no-op when there is no active trigger
};

export interface UsePromptInputTokensOptions<T> {
  /**
   * Whether the query may contain spaces. When false, the menu closes at the first space after the
   * trigger instead of treating the rest of the sentence as the query.
   *
   * @default false
   */
  allowsSpaces?: boolean;
  /** Initial value when the field is uncontrolled. */
  defaultValue?: TokenFieldValue<T>;
  /** Called whenever the field value changes. */
  onChange?: (value: TokenFieldValue<T>) => void;
  /** Strings that open the suggestion menu at a word boundary. @default ["@", "/"] */
  triggers?: string[];
  /** Field value when the field is controlled. */
  value?: TokenFieldValue<T>;
}

export interface PromptInputTokenState<T = unknown> {
  /** Position of the active trigger, or `null` when no trigger is active. */
  anchor: Position | null;
  /**
   * Hides the suggestion menu without inserting a token, until the next edit or caret move.
   * Escape is stronger: it keeps the menu closed until the caret leaves the current trigger.
   */
  close: () => void;
  /** The contenteditable element rendered by `PromptInput.TokenInput`. */
  inputRef: RefObject<HTMLDivElement | null>;
  /** Replaces the active trigger and its query with a token. */
  insertToken: (
    text: string,
    options?: { appendSpace?: boolean; value?: T }
  ) => void;
  /** Whether the suggestion menu should be open. */
  isOpen: boolean;
  /** Text typed after the trigger, without the trigger itself. */
  query: string;
  /** Replaces the field value. */
  setValue: (
    value:
      TokenFieldValue<T> | ((value: TokenFieldValue<T>) => TokenFieldValue<T>)
  ) => void;
  /** The active trigger, or `null` when no trigger is active. */
  trigger: string | null;
  /** The current field value. */
  value: TokenFieldValue<T>;
}

/**
 * Tracks a `PromptInput.TokenInput` value and resolves the trigger the caret currently sits in, so
 * a suggestion menu can be filtered and committed as a token.
 *
 * @remarks TokenField is an alpha React Aria Components API and may change.
 */
export function usePromptInputTokens<T = unknown>(
  options: UsePromptInputTokensOptions<T> = {}
): PromptInputTokenState<T> {
  const {
    allowsSpaces = false,
    defaultValue,
    onChange,
    triggers = DEFAULT_TRIGGERS,
    value: valueProp,
  } = options;

  const inputRef = useRef<HTMLDivElement | null>(null);
  const emptyValue = useMemo(() => new TokenFieldValue<T>([]), []);
  const [dismissedKey, setDismissedKey] = useState<string | null>(null);
  const [isSelectionOutside, setIsSelectionOutside] = useState(false);
  const [isClosed, setIsClosed] = useState(false);

  const [value, setValue] = useControlledState(
    valueProp,
    defaultValue ?? emptyValue,
    onChange
  );

  const [syncedValue, setSyncedValue] = useState(value);
  if (syncedValue !== value) {
    setSyncedValue(value);
    setIsSelectionOutside(false);
    setIsClosed(false);
  }

  const triggersKey = triggers.join('\0');
  const sortedTriggers = useMemo(
    () =>
      triggersKey
        .split('\0')
        .filter(Boolean)
        .sort((a, b) => b.length - a.length),
    [triggersKey]
  );

  const triggerPattern = useMemo(
    () =>
      sortedTriggers.length > 0
        ? new RegExp(
            `(?<=^|\\s)(?:${sortedTriggers.map(escapeRegExp).join('|')})`
          )
        : null,
    [sortedTriggers]
  );

  const activeMatch = useMemo(() => {
    if (!triggerPattern) return null;

    const caret = value.caretPosition;
    const anchor = value.findText(
      caret,
      TokenFieldValue.Direction.Backward,
      triggerPattern
    );
    if (!anchor) return null;

    const slice = value.slice(anchor, caret);
    if (slice.segments.some((segment) => segment.type === 'token')) return null;

    const text = slice.toString();
    const trigger = sortedTriggers.find((item) => text.startsWith(item));
    if (!trigger) return null;

    const query = text.slice(trigger.length);
    if (query.includes('\n') || (!allowsSpaces && /\s/.test(query))) {
      return null;
    }

    return {
      anchor,
      length: text.length,
      query,
      trigger,
    };
  }, [allowsSpaces, sortedTriggers, triggerPattern, value]);

  const activeMatchKey = activeMatch ? getTriggerKey(activeMatch) : null;
  if (dismissedKey !== null && dismissedKey !== activeMatchKey) {
    setDismissedKey(null);
  }

  const activeMatchRef = useRef(activeMatch);
  useLayoutEffect(() => {
    activeMatchRef.current = activeMatch;
  }, [activeMatch]);

  const hasActiveMatch = activeMatch !== null;
  const isFocused = useSyncExternalStore(
    useCallback(
      (onStoreChange) => {
        const input = inputRef.current;
        if (!hasActiveMatch || !input) return noopSubscribe;
        input.addEventListener('focus', onStoreChange);
        input.addEventListener('blur', onStoreChange);
        return () => {
          input.removeEventListener('focus', onStoreChange);
          input.removeEventListener('blur', onStoreChange);
        };
      },
      [hasActiveMatch]
    ),
    () => {
      const input = inputRef.current;
      return input !== null && input.ownerDocument.activeElement === input;
    },
    () => false
  );

  useEffect(() => {
    const input = inputRef.current;
    if (!hasActiveMatch || !input) return;

    let frame = 0;
    const updateSelectionOutside = () => {
      const match = activeMatchRef.current;
      const selection = document.getSelection();
      const focusNode = selection?.focusNode;
      if (!(match && selection && focusNode && input.contains(focusNode))) {
        return;
      }

      const { anchor, length } = match;
      try {
        const start = tokenFieldPositionToDOMRange(input, anchor);
        const end = tokenFieldPositionToDOMRange(input, {
          index: anchor.index,
          offset: anchor.offset + length,
        });
        const range = document.createRange();
        range.setStart(start.startContainer, start.startOffset);
        range.setEnd(end.endContainer, end.endOffset);
        setIsSelectionOutside(
          range.comparePoint(focusNode, selection.focusOffset) !== 0
        );
      } catch {
        // Ignore transient DOM/selection mismatches while composing.
      }
    };

    const scheduleUpdate = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(updateSelectionOutside);
    };

    document.addEventListener('selectionchange', scheduleUpdate);
    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener('selectionchange', scheduleUpdate);
    };
  }, [hasActiveMatch, inputRef]);

  useEffect(() => {
    const input = inputRef.current;
    if (!hasActiveMatch || !input) return;

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || event.isComposing) return;
      const match = activeMatchRef.current;
      if (match) setDismissedKey(getTriggerKey(match));
    };

    input.addEventListener('keydown', onKeyDown);
    return () => input.removeEventListener('keydown', onKeyDown);
  }, [hasActiveMatch, inputRef]);

  const isOpen =
    hasActiveMatch &&
    isFocused &&
    !isSelectionOutside &&
    !isClosed &&
    dismissedKey !== activeMatchKey;

  const close = useCallback(() => setIsClosed(true), []);

  const insertToken = useCallback(
    (text: string, options?: { appendSpace?: boolean; value?: T }) => {
      const match = activeMatchRef.current;
      if (!match) return;

      const { anchor, length } = match;
      setValue((current) =>
        current.replaceRangeWithSegments(
          anchor,
          {
            index: anchor.index,
            offset: anchor.offset + length,
          },
          [
            {
              text,
              type: 'token',
              value: options?.value,
            },
            ...(options?.appendSpace === false
              ? []
              : [{ text: ' ', type: 'text' as const }]),
          ],
          false
        )
      );
    },
    [setValue]
  );

  return {
    anchor: activeMatch?.anchor ?? null,
    close,
    inputRef,
    insertToken,
    isOpen,
    query: activeMatch?.query ?? '',
    setValue,
    trigger: activeMatch?.trigger ?? null,
    value,
  };
}
