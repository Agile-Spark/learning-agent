import { ClassroomPage } from '@/components/classroom/classroom-page';
import { Shell } from '@/components/shell';

type Props = {
  params: Promise<{ goalId: string }>;
};

export default async function Classroom({ params }: Props) {
  const { goalId } = await params;
  return (
    <Shell>
      <ClassroomPage goalId={goalId} />
    </Shell>
  );
}
