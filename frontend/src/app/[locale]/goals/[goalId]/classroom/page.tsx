import { ClassroomPage } from '@/views/classroom-page';
import { Shell } from '@/views/shell';

type Props = {
  params: Promise<{ goalId: string }>;
};

export default async function Classroom({ params }: Props) {
  const { goalId } = await params;
  return (
    <Shell fullWidth>
      <ClassroomPage goalId={goalId} />
    </Shell>
  );
}
