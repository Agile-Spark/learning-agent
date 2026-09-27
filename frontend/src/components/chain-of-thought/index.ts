import type { ComponentProps } from 'react';
import {
  ChainOfThoughtContent,
  ChainOfThoughtRoot,
  ChainOfThoughtStep,
  ChainOfThoughtSteps,
  ChainOfThoughtTrigger,
} from '@/components/chain-of-thought/ChainOfThought';

export const ChainOfThought = Object.assign(ChainOfThoughtRoot, {
  Content: ChainOfThoughtContent,
  Root: ChainOfThoughtRoot,
  Step: ChainOfThoughtStep,
  Steps: ChainOfThoughtSteps,
  Trigger: ChainOfThoughtTrigger,
});

export type ChainOfThought = {
  ContentProps: ComponentProps<typeof ChainOfThoughtContent>;
  Props: ComponentProps<typeof ChainOfThoughtRoot>;
  RootProps: ComponentProps<typeof ChainOfThoughtRoot>;
  StepProps: ComponentProps<typeof ChainOfThoughtStep>;
  StepsProps: ComponentProps<typeof ChainOfThoughtSteps>;
  TriggerProps: ComponentProps<typeof ChainOfThoughtTrigger>;
};

export {
  ChainOfThoughtContent,
  ChainOfThoughtRoot,
  ChainOfThoughtStep,
  ChainOfThoughtSteps,
  ChainOfThoughtTrigger,
};
export type { ChainOfThoughtVariants } from '@/components/chain-of-thought/chain-of-thought.styles';
export { chainOfThoughtVariants } from '@/components/chain-of-thought/chain-of-thought.styles';
export type {
  ChainOfThoughtContentProps,
  ChainOfThoughtProps,
  ChainOfThoughtRootProps,
  ChainOfThoughtStepProps,
  ChainOfThoughtStepsProps,
  ChainOfThoughtTriggerProps,
} from '@/components/chain-of-thought/ChainOfThought';
