import { GoalDetailPage } from '@/views/goal-detail-page';
import { Shell } from '@/views/shell';

type Props = {
  params: Promise<{ goalId: string }>;
};

export default async function GoalDetail({ params }: Props) {
  const { goalId } = await params;
  return (
    <Shell>
      <GoalDetailPage goalId={goalId} />
    </Shell>
  );
}
