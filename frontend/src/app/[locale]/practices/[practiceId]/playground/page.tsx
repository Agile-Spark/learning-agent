import { PlaygroundPage } from '@/views/playground-page';
import { Shell } from '@/views/shell';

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
