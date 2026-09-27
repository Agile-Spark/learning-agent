'use client';

import {
  type ComponentProps,
  type ComponentPropsWithRef,
  type ReactElement,
  type ReactNode,
  useCallback,
  useLayoutEffect,
  useMemo,
  useRef,
} from 'react';
import { jsx } from 'react/jsx-runtime';
import { Autocomplete as AutocompletePrimitive } from 'react-aria-components/Autocomplete';
import { Popover as PopoverPrimitive } from 'react-aria-components/Popover';
import type { TokenSegment } from 'react-aria-components/TokenField';
import {
  Token as TokenPrimitive,
  TokenField,
  tokenFieldPositionToDOMRange,
  TokenInput as TokenInputPrimitive,
} from 'react-aria-components/TokenField';
import {
  hasPromptInputAttachments,
  isPromptInputGenerating,
  isPromptInputTokenInputExpanded,
} from '@/components/prompt-input/prompt-input.utils';
import { usePromptInputContext } from '@/components/prompt-input/PromptInputContext';
import type { PromptInputTokenState } from '@/components/prompt-input/use-prompt-input-tokens';
import { composeTwRenderProps } from '@/components/utils/compose';
import { mergeRefs } from '@react-aria/utils';

export interface PromptInputTokensProps extends ComponentProps<
  typeof AutocompletePrimitive
> {}

/**
 * Connects a `PromptInput.TokenInput` to its suggestion menu so arrow keys and Enter move through
 * the menu while the caret stays in the field. Wrap both the field and
 * `PromptInput.TokenSuggestions` with it. Renders no DOM of its own.
 *
 * @remarks Every menu and list box rendered inside it joins the suggestion collection, so keep the
 * toolbar and any other menus outside.
 */
export const PromptInputTokens = (props: PromptInputTokensProps) =>
  jsx(AutocompletePrimitive, { ...props });

export interface PromptInputTokenProps extends ComponentPropsWithRef<
  typeof TokenPrimitive
> {}

/** A non-editable inline token inside `PromptInput.TokenInput`. */
export const PromptInputToken = ({
  className,
  ...props
}: PromptInputTokenProps) => {
  const { slots } = usePromptInputContext();
  return jsx(TokenPrimitive, {
    className: composeTwRenderProps(className, slots?.token()),
    'data-slot': 'prompt-input-token',
    ...props,
  });
};

const defaultTokenRenderer = (segment: TokenSegment) =>
  jsx(PromptInputToken, { children: segment.text });

export interface PromptInputTokenInputProps<T = unknown> extends Omit<
  ComponentPropsWithRef<typeof TokenInputPrimitive>,
  'children'
> {
  'aria-label'?: string;
  /** Whether Shift+Enter inserts a newline. @default true */
  allowsNewlines?: boolean;
  /** Renders each token segment. Defaults to `PromptInput.Token`. */
  children?: (segment: TokenSegment<T>) => ReactElement;
  /** Defaults to the composer's disabled state and its run lock. */
  isDisabled?: boolean;
  /** Whether the field can be edited. */
  isReadOnly?: boolean;
  /** Text shown while the field is empty. */
  placeholder?: string;
  /** Token state from `usePromptInputTokens`. */
  tokens: PromptInputTokenState<T>;
}

/**
 * An editable prompt field that renders inline tokens, as an alternative to `PromptInput.TextArea`.
 *
 * @remarks TokenField is an alpha React Aria Components API and may change.
 */
export const PromptInputTokenInput = <T,>({
  allowsNewlines = true,
  'aria-label': ariaLabel = 'Message input',
  children,
  className,
  isDisabled: isDisabledProp,
  isReadOnly,
  placeholder = 'What do you want to know?',
  ref,
  tokens,
  ...props
}: PromptInputTokenInputProps<T>) => {
  const {
    allowSubmitWhileRunning,
    disabled,
    layout,
    lockInputOnRun,
    onSubmit,
    setExpanded,
    setValue,
    slots,
    status,
    tokenInputRef,
  } = usePromptInputContext();

  const { inputRef, setValue: setTokenValue, value } = tokens;
  const isGenerating = isPromptInputGenerating(status);
  const isDisabled =
    isDisabledProp ?? (disabled || (lockInputOnRun && isGenerating));
  const flatValue = value.toString();
  const lastFlatValueRef = useRef<string | null>(null);

  const mergedRef = useMemo(
    () => mergeRefs(ref ?? null, inputRef, tokenInputRef),
    [inputRef, ref, tokenInputRef]
  );

  // Flatten TokenFieldValue into the composer string value for Send / onValueChange.
  useLayoutEffect(() => {
    if (lastFlatValueRef.current !== flatValue) {
      lastFlatValueRef.current = flatValue;
      setValue(flatValue);
    }
  }, [flatValue, setValue]);

  useLayoutEffect(() => {
    const input = inputRef.current;
    if (!input) return;
    if (placeholder) {
      input.setAttribute('aria-placeholder', placeholder);
    } else {
      input.removeAttribute('aria-placeholder');
    }
  }, [inputRef, placeholder]);

  useLayoutEffect(() => {
    const input = inputRef.current;
    if (!input || layout === 'stacked') return;

    const hasAttachments = hasPromptInputAttachments(input);
    const hasText = flatValue.length > 0;
    if (
      hasAttachments ||
      (hasText && isPromptInputTokenInputExpanded(input, flatValue))
    ) {
      setExpanded(true);
    } else if (!hasText && !hasAttachments) {
      setExpanded(false);
    }
  }, [flatValue, inputRef, layout, setExpanded]);

  return jsx(TokenField, {
    allowsNewlines,
    'aria-label': ariaLabel,
    isDisabled,
    isReadOnly,
    value,
    onChange: setTokenValue,
    onSubmit: () => {
      if (isGenerating && !allowSubmitWhileRunning) return;
      onSubmit?.();
    },
    children: jsx(TokenInputPrimitive, {
      ref: mergedRef,
      className: composeTwRenderProps(className, slots?.tokenInput()),
      'data-empty': flatValue.length === 0 || undefined,
      'data-placeholder': placeholder,
      'data-slot': 'prompt-input-token-input',
      ...props,
      children: children ?? defaultTokenRenderer,
    }),
  });
};

export interface PromptInputTokenSuggestionsProps<T = unknown> extends Omit<
  ComponentPropsWithRef<typeof PopoverPrimitive>,
  'children' | 'getTargetRect' | 'triggerRef'
> {
  children: ReactNode;
  /**
   * Overrides whether the menu is open. Narrow the token state with it when a trigger is active but
   * has no matches, e.g. `isOpen={tokens.isOpen && items.length > 0}`.
   *
   * @default tokens.isOpen
   */
  isOpen?: boolean;
  /** Token state from `usePromptInputTokens`. */
  tokens: PromptInputTokenState<T>;
}

/** A suggestion menu anchored to the caret of the active trigger in `PromptInput.TokenInput`. */
export const PromptInputTokenSuggestions = <T,>({
  children,
  className,
  isOpen: isOpenProp,
  onOpenChange,
  placement = 'bottom start',
  tokens,
  ...props
}: PromptInputTokenSuggestionsProps<T>) => {
  const { slots } = usePromptInputContext();
  const { anchor, close, inputRef } = tokens;
  const isOpen = isOpenProp ?? tokens.isOpen;

  const getTargetRect = useCallback(
    (trigger: Element) => {
      if (anchor) {
        try {
          return tokenFieldPositionToDOMRange(
            trigger,
            anchor
          ).getBoundingClientRect();
        } catch {
          // Fall back to the trigger bounds when the caret range is unavailable.
        }
      }
      return trigger.getBoundingClientRect();
    },
    [anchor]
  );

  return jsx(PopoverPrimitive, {
    isNonModal: true,
    className: composeTwRenderProps(className, slots?.tokenSuggestions()),
    'data-slot': 'prompt-input-token-suggestions',
    getTargetRect,
    isOpen,
    placement,
    trigger: 'MenuTrigger',
    triggerRef: inputRef,
    onOpenChange: (open: boolean) => {
      onOpenChange?.(open);
      if (!open) close();
    },
    ...props,
    children,
  });
};
