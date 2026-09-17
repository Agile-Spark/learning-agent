import { PlaygroundPage } from '@/components/practice/playground-page';
import { Shell } from '@/components/shell';

type Props = {
  params: Promise<{ practiceId: string }>;
};

export default async function Playground({ params }: Props) {
  const { practiceId } = await params;
  return (
    <Shell>
      <PlaygroundPage practiceId={practiceId} />
    </Shell>
  );
}
